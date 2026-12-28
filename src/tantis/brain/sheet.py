"""Questions as the page's own controls: radio buttons, tick boxes, tiles and
boxes to type in, one question on the page or many (Brightspace, MyLab Math,
IXL). exam.py is for pages with lettered choices that a picture shows.

22 December, on made-up pages in those styles: the letters were looked for in
the picture, so a plain radio button was never found, and a box to type the
answer in was no choice at all.

  read_items(controls, ...)  the questions on the screen, with their controls
  solve(...)                 the answers, by the solver, several at a time
  SheetSteps                 the steps, a part of Brain: select, type, check, go on
"""

from __future__ import annotations

import asyncio
import copy
import math
import re
import time
from dataclasses import dataclass, field

from ..commands import quote
from ..plain_maths import plain_maths
from ..types import Frame, Message
from . import exam as ex
from .aim import _usable
from .cards import name_of
from .stages import Stages, which_question

PICKS = {"AXRadioButton": "one", "AXCheckBox": "many"}
BOXES = ("AXTextField", "AXTextArea", "AXComboBox", "AXIncrementor")
LIST = "AXPopUpButton"  # a blank with a list to choose from
AT_ONCE = 5  # questions in one go to the solver
SCREENS = 25  # scrolled at most
# Buttons that are never an answer.
_NO_TILE = re.compile(
    # Whole words: "Flagella", "Checks and balances", "Helper T cells" and "log 5" are answers.
    r"\W*(?:submit\b.*|check\b.*|next\b.*|prev(?:ious)?\b.*|back\b.*|skip\b.*|help\b.*|hints?\b.*|view .*|show .*|get .*|menu|more|settings|calculator|clear\b.*|save\b.*|close|cancel|ok|got it|(?:sign|log) ?(?:in|out|up|off|on)\b.*"
    r"|finish\b.*|end (?:quiz|test|exam|attempt|review|session|assignment|practice)\b.*|exit\b.*|quit\b.*|retry|try .*|reset|undo|redo|learn .*|watch .*|video|search|share|print|report .*|flag\b.*|bookmark\b.*|scratchpad|formula.*|notes?|grades?|content|quizzes|home|[a-j]|[^\w\d<>=]*"
    # A chat's buttons, and those of Boilerexams
    r"|copy (?:prompt|response|link|text|code|question\b.*)|edit|(?:good|bad) response|new chat|expand navigation|strikethrough option.*|search pages"
    # 23 December: "Continue" came where Submit was, passed for one more choice, and the same question was answered again.
    r"|continue|confirm(?: (?:my |your )?answer)?|grade(?: it| this)?|done|start(?: over| again)?|pause|resume|highlight(?:er)?|mark (?:for|to) review|mark as .*|read aloud|text to speech|listen|zoom (?:in|out)|full ?screen|go to (?:the )?next.*|feedback|dark mode)\W*",
    re.I,
)
_ASKS = re.compile(
    r"\?|\b(?:solve|find|which|what|choose|select|pick|evaluate|simplify|is the|are the|true or false|determine|identify|compute|calculate|complete|classify|match|how many|write|factor|round|compare|order)\b",
    re.I,
)
_HEAD = re.compile(r"^(?:question|problem|exercise|item|q)\s*#?\s*\d{1,3}\b(?:\s*of\s*\d+)?|^#?\d{1,3}\s*[.)]$|^#?\d{1,3}[.)]\s+\S", re.I)
_HEAD_ONLY = re.compile(r"^(?:(?:question|problem|exercise|item|q)\s*#?\s*\d{1,3}\b(?:\s*of\s*\d+)?|#?\d{1,3}\s*[.)])[\s.:]*(?:\(?\d+ points?\)?)?\s*", re.I)
_HINT = re.compile(r"\W*(?:round|simplify|type|enter|use|write|give|express|do not|don't|include|your answer|(?:in)?correct)\b|\(", re.I)  # what stands under a blank
_NUMBER = re.compile(r"(?:question|problem|exercise|item|q)?\s*#?\s*(\d{1,3})\b", re.I)
_MATHS = re.compile(r"[=+\u2212\u00d7\u00f7\u221a\u222b^<>\u2264\u2265\u03c0\u221e|]|\d\s*[-/*]\s*\d|\b[a-z]\s?\(\s?[-\u2212]?\w\s?\)|_\{?\w")
_NO_LIST = re.compile(r"\b(?:language|account|profile|menu|more|options|settings|sort|filter|jump to|course|grade level|zoom|view)\b", re.I)
_SEARCHES = re.compile(r"\b(?:search|address|find in|url|ask gemini|message)\b", re.I)


@dataclass
class Item:
    text: str  # the question; [blank 1] where something is to be typed
    kind: str  # one, many (tick boxes), tiles, fill
    choices: list[tuple[str, dict]] = field(default_factory=list)
    boxes: list[dict] = field(default_factory=list)
    lists: dict[int, list[str]] = field(default_factory=dict)  # what a blank has to choose from
    number: int | None = None
    core: str = ""  # without what stands under the last blank: "That is correct." comes there
    top: int = 0
    bottom: int = 0
    known: str = ""  # its key from before a scroll took its first line off the screen
    pictured: bool = False  # maths or a figure: the words alone may miss a power

    @property
    def key(self) -> str:
        """The same after a scroll: a power may then be read as one, or not (22 December: a question solved twice)."""

        if self.known:
            return self.known

        def bare(text: str) -> str:
            return re.sub(r"[\s^_(){}.,;:]+", "", text.lower())

        return f"{bare(self.core or self.text)[-160:]}|{'|'.join(bare(c) for c, _ in self.choices)}"

    @property
    def picked(self) -> list[int]:
        return [i for i, (_, el) in enumerate(self.choices) if is_on(el)]


def _a_part(key: str, known: str) -> bool:
    """The same question, one time with some of its choices off the screen."""
    (a, *some), (b, *every) = key.split("|"), known.split("|")
    few, more = sorted((some, every), key=len)
    return min(len(a), len(b)) >= 12 and (a.endswith(b) or b.endswith(a)) and len(few) < len(more) and any(more[i : i + len(few)] == few for i in range(len(more)))


def is_on(el: dict) -> bool:
    return str(el.get("value", "")).strip().lower() in ("1", "true", "on", "selected") or el.get("selected") is True


def _in_box(el: dict) -> str:
    """What a blank says now."""
    return str(el.get("value") or (el.get("title") if el.get("role") == LIST else "") or "")


def _spot(el: dict) -> tuple:
    return name_of(el), el.get("x"), el.get("y")


def list_lines(controls: list[dict], box: dict, height: int, was: set[tuple] = frozenset()) -> list[dict]:
    """The lines of the list that is open under `box`. `was`: what the page showed before it opened, which is no
    line of it (22 December: with a menu that could not be read, the names of the fields below were taken for its lines)."""
    menu = [el for el in controls if el.get("layer") in ("menu", "popover") or el.get("role") == "AXMenuItem"]
    shown = menu or [
        el for el in controls
        if el.get("role") in ("AXStaticText", "AXCell", "AXRow") and _spot(el) not in was and el["y"] >= box["y"] + box["h"] - 2 and abs(el["x"] - box["x"]) < 60
    ]  # fmt: skip
    return [el for el in shown if _usable(el) and name_of(el) and 0.08 * height < _mid(el)[1] < height]


def _mid(el: dict) -> tuple[int, int]:
    return el["x"] + el["w"] // 2, el["y"] + el["h"] // 2


def inside(area, el: dict) -> bool:
    if not all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")):
        return False
    x, y = _mid(el)
    return area[0] <= x < area[0] + area[2] and area[1] <= y < area[1] + area[3]


def _same_row(a: dict, b: dict) -> bool:
    return abs(_mid(a)[1] - _mid(b)[1]) <= max(6, min(max(a["h"], b["h"]) // 2, 30))


def _joined(texts: list[dict]) -> str:
    """The texts in one line; a small one that sits higher is a power, one that sits lower an index."""
    out, last = "", None
    for el in texts:
        said = " ".join(str(el.get("value") or el.get("title") or "").split())
        if not said:
            continue
        if last is not None and el["h"] < 0.95 * last["h"] and len(said) <= 6 and -2 <= el["x"] - (last["x"] + last["w"]) <= 6 and abs(_mid(el)[1] - _mid(last)[1]) < last["h"]:
            up = _mid(last)[1] - _mid(el)[1]
            if abs(up) >= (0.08 if el["h"] < 0.86 * last["h"] else 0.2) * last["h"]:
                out = out.rstrip() + ("^" if up > 0 else "_") + (said if len(said) == 1 else f"({said})")
                continue  # the next text is beside the big one, not beside this
        out += (" " if out else "") + said
        last = el
    return out


def _words(el: dict) -> str:
    return str(el.get("value") or el.get("title") or "")


def _full(el: dict) -> str:
    """A choice's name with its last bracket: "O(n^2)"."""
    name, raw = name_of({**el, "value": ""}), " ".join(str(el.get("title") or el.get("label") or "").split())
    return raw if name and raw.startswith(name) and len(raw) - len(name) <= 2 else name or raw


def _label(name: str, printed: str) -> str:
    """The control's own name, unless it has none, or the page prints it with a power: "x2" and "x^2"."""
    return printed if not name or "^" in printed and re.sub(r"[\s^()_]", "", printed) == re.sub(r"[\s^()_]", "", name) else name


def _cut_to_question(texts: list[dict]) -> list[dict]:
    """From the last "Question 3" on; else what stands close above."""
    for i in range(len(texts) - 1, -1, -1):
        if _HEAD.match(str(texts[i].get("value") or "").strip()):
            return texts[i:]
    out: list[dict] = []
    for el in reversed(texts):
        if out and out[-1]["y"] - (el["y"] + el["h"]) > 90 or len(out) >= 24:
            break
        out.append(el)
    return out[::-1]


def _in_a_sentence(core: str) -> bool:
    """ "… to the square of the [blank 1] between them.": a blank that a sentence goes around, not a field with a name."""
    before, blank, after = core.partition("[blank 1]")
    lead, words = (len(re.findall(r"[^\W\d_]{2,}", part)) for part in (before, re.sub(r"\[blank \d+\]", " ", before + after)))
    return bool(blank) and words >= 5 and lead not in (1, 2, 3) and bool(re.search(r"[^\W_][,;]?\s*$", before) or not before.strip()) and bool(re.match(r"\s*(?:[a-z,;]|\.\s*$)", after) or re.search(r"\b(?:is|are|was|were|equals?|called)\s*$", before))


def lettered(items: list[Item]) -> bool:
    """One question whose choices are called A, B, C: a page for exam.py. 22 December, Boilerexams: its choices are radio
    buttons too, but their names lose the formulas ("A 1 3 ( cos t") and the graphs (only "A"), and those below the screen are missing."""
    return len(items) == 1 and items[0].kind == "one" and all(re.match(rf"\(?{chr(65 + i)}(?:$|[\s).:])", name) for i, (name, _) in enumerate(items[0].choices))


def browser_tabs(controls: list[dict], area=None) -> int:
    """How far to the right a browser's sidebar with tabs goes; 0 without one. 22 December, 20:02: the tabs in Safari's
    sidebar are radio buttons, the open one is "selected": a question that the user had answered, and the exam was over.
    23 December: pinned tabs in the bar at the top are no sidebar; the left of the page below them was passed over."""
    return max((el["x"] + el["w"] for el in _sidebar_tabs(controls, area) if el["w"] < 500), default=0)


def _sidebar_tabs(controls: list[dict], area=None) -> list[dict]:
    left, bar = (area[0], area[1]) if area is not None else (0, 0)
    bar += 100  # the address field, and a row of tabs under it
    return [
        el for el in controls
        if el.get("role") == "AXRadioButton" and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))
        and (area is None or area[0] <= el["x"] < area[0] + area[2]) and 0 <= el["x"] - left <= 60 and el["y"] + el["h"] // 2 >= bar
        and (str(el.get("id") or "").startswith("TabBarTab") or el["x"] - left <= 14 and el["w"] >= 28 and el["h"] >= 20)
    ]  # fmt: skip


def without_tabs(controls: list[dict], area=None) -> list[dict]:
    """Without the tabs in the sidebar and the words on them, for reading a form. 24 December: in Zen's compact mode it lies over the left of the page,
    hidden, and "Back to pinned url" from a pinned tab was taken for the question of the boxes beside it."""
    tabs = [(str(t.get("title") or t.get("label") or ""), t) for t in _sidebar_tabs(controls, area)]

    def on_a_tab(el: dict) -> bool:
        return el.get("role") == "AXStaticText" and any(
            name and el.get("ancestor") == name and t["x"] <= el["x"] < t["x"] + t["w"] and t["y"] - 2 <= el["y"] <= t["y"] + t["h"] for name, t in tabs
        )

    return [el for el in controls if not on_a_tab(el) and not any(el is t for _, t in tabs)] if tabs else controls


def tabs_over_page(controls: list[dict], area=None) -> int:
    """The right edge of a sidebar that lies over the page; 0 when it stands beside it or there is none. 23 December:
    in Zen's compact mode the tabs slide out over the page while the pointer is at the left edge. All that began under
    them was passed over, choices too, and a quiz was then done from its picture, wrongly."""
    edge = browser_tabs(controls, area)
    if not edge:
        return 0
    left, bar = (area[0], area[1] + 100) if area is not None else (0, 100)
    for el in controls:
        if not all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) or not left <= el["x"] < edge or el["y"] < bar:
            continue
        crosses = el.get("role") in ("AXStaticText", "AXTextField", "AXTextArea", "AXHeading") and el["x"] + el["w"] > edge + 60
        if crosses or el.get("role") == "AXCheckBox" or el.get("role") == "AXRadioButton" and el["w"] <= 24:
            return edge
    return 0


def update_box(controls: list[dict], area=None) -> dict | None:
    """The button that closes the browser's own box about an update: "Update available", with Dismiss beside Download.
    23 December, live in Zen: it came up between two exams, over the page, and in compact mode it held the tabs there
    too. No question was found, and the small model did the exam its own way. Never the other button."""
    put = [el for el in controls if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    name = lambda el: " ".join(str(el.get("title") or el.get("label") or el.get("value") or "").split())  # noqa: E731
    top = area[1] if area is not None else 0
    for el in put:
        if el.get("role") != "AXButton" or not re.fullmatch(r"dismiss|not now|close", name(el), re.I) or el["y"] - top > 330:
            continue
        beside = any(
            b.get("role") == "AXButton" and abs(b["y"] - el["y"]) <= 6 and abs(b["x"] - el["x"]) <= 260 and re.match(r"download|restart|update|learn more", name(b), re.I) for b in put
        )
        if beside and any(
            t.get("role") in ("AXStaticText", "AXHeading") and 0 < el["y"] - t["y"] <= 170 and abs(t["x"] - el["x"]) <= 420
            and re.match(r"update available|restart to update|(?:can.t|cannot|unable to) update|update (?:zen|firefox)", name(t), re.I)
            for t in put
        ):  # fmt: skip
            return el
    return None


def read_items(controls: list[dict], width: int, height: int, area=None) -> list[Item]:
    """The questions on the screen, in the order of the page."""
    sidebar = browser_tabs(controls, area)
    top = max(0.1 * height, area[1] + 0.08 * height if area is not None else 0)
    items: list[Item] = []
    buf: list[dict] = []
    pictures: list[dict] = []
    cur: Item | None = None
    last: dict | None = None
    tiles: list[dict] = []
    tile_buf: list[dict] = []
    beside: dict[int, list[dict]] = {}  # the texts beside a button to pick, or among the boxes of a question

    def under_a_blank() -> None:
        """23 December: without numbers, the next question passed for a line under the blank above it, and had no words itself."""
        nonlocal buf, cur
        if buf or cur is None or cur.kind != "fill":
            return
        parts, end = beside.get(id(cur), []), max(b["y"] + b["h"] for b in cur.boxes)
        at = next((i for i, p in enumerate(parts) if p["y"] >= end and _ASKS.search(_words(p)) and not _HINT.match(_words(p))), None)
        if at is not None:
            buf, beside[id(cur)], cur = parts[at:], parts[:at], None

    def start(kind: str, el: dict) -> Item:
        nonlocal buf
        if kind != "fill":
            under_a_blank()
        texts = _cut_to_question(buf)
        said = _joined(texts)
        it = Item(said, kind, top=min([el["y"], *(t["y"] for t in texts)]), bottom=el["y"] + el["h"])
        if texts and _HEAD.match(str(texts[0].get("value") or "").strip()) and (m := _NUMBER.match(said)):
            it.number = int(m[1])
        buf = []
        items.append(it)
        return it

    def end_tiles() -> None:
        nonlocal tiles, buf, tile_buf
        if [_full(t) for t in tiles] == [str(i + 1) for i in range(len(tiles))] and all(t["w"] <= 48 for t in tiles):
            tiles = []  # 1 2 3 4 5: the pages of the quiz
        asked = _cut_to_question(tile_buf)
        # 22 December: "5." and "Express log(x^2) as a single term" has none of the words of _ASKS, and was passed over.
        numbered = bool(asked) and _HEAD.match(_words(asked[0]).strip()) and len(_HEAD_ONLY.sub("", _joined(asked)).split()) >= 3
        if len(tiles) >= 2 and (numbered or _ASKS.search(_joined(asked))):
            buf, keep = tile_buf, buf
            it = start("tiles", tiles[0])
            it.choices = [(_full(t), t) for t in tiles]
            it.bottom = max(t["y"] + t["h"] for t in tiles)
            buf = keep
        tiles, tile_buf = [], []

    def inside_a_button(el: dict) -> bool:
        x, y = _mid(el)
        # It has to fit in: the middle of a question of two lines lay on the list in its second line, and it was not read.
        return any(b["x"] <= x < b["x"] + b["w"] and b["y"] <= y < b["y"] + b["h"] and el["w"] <= b["w"] + 8 and el["h"] <= b["h"] + 8 and name_of(b) for b in buttons)

    here = []
    for el in controls:
        if not _usable(el) and el.get("role") not in ("AXStaticText", "AXImage"):
            continue
        if any(not isinstance(el.get(k), int) for k in ("x", "y", "w", "h")):
            continue
        x, y = _mid(el)
        if not (0 <= x < width and top <= y < height) or area is not None and not (area[0] <= x < area[0] + area[2] and area[1] <= y < area[1] + area[3]):
            continue
        if el.get("layer") in ("menu", "popover") or el["x"] < sidebar - 4 or str(el.get("id") or "").startswith("TabBarTab"):
            continue
        here.append(el)
    buttons = [el for el in here if el.get("role") in ("AXButton", "AXLink", "AXPopUpButton", "AXMenuButton", "AXTab")]
    for el in here:
        role = el.get("role")
        if role == "AXStaticText":
            if inside_a_button(el):
                continue
            said = str(el.get("value") or el.get("title") or "").strip()
            if cur is not None and last is not None:
                if cur.kind in ("one", "many"):
                    if _same_row(el, last) and el["x"] >= last["x"]:
                        beside.setdefault(id(last), []).append(el)
                        cur.bottom = max(cur.bottom, el["y"] + el["h"])
                        continue
                    if any(said and said in c for c, _ in cur.choices[-1:]):
                        cur.bottom = max(cur.bottom, el["y"] + el["h"])
                        continue  # the second line of a long choice
                elif cur.kind == "fill" and (_same_row(el, last) or len(said) <= 60 and el["y"] - (last["y"] + last["h"]) < 60) and not _HEAD.match(said):
                    beside.setdefault(id(cur), []).append(el)
                    cur.bottom = max(cur.bottom, el["y"] + el["h"])
                    continue
            cur = None
            buf.append(el)
        elif role in PICKS:
            end_tiles()
            kind = PICKS[role]
            if cur is None or cur.kind != kind:
                cur = start(kind, el)
            cur.choices.append((_full(el), el))
            cur.bottom = max(cur.bottom, el["y"] + el["h"])
            last = el
        elif role in BOXES:
            if _SEARCHES.search(f"{el.get('label', '')} {el.get('placeholder', '')} {el.get('title', '')}"):
                continue
            end_tiles()
            if cur is None or cur.kind != "fill":
                cur = start("fill", el)
            cur.boxes.append(el)
            beside.setdefault(id(cur), []).append({**el, "value": f"[blank {len(cur.boxes)}]"})
            cur.bottom = max(cur.bottom, el["y"] + el["h"])
            last = el
        elif role == LIST and (cur is not None and cur.kind == "fill" or buf) and not _NO_LIST.search(f"{el.get('title', '')} {el.get('label', '')}"):
            end_tiles()
            if cur is None or cur.kind != "fill":
                cur = start("fill", el)
            cur.boxes.append(el)
            beside.setdefault(id(cur), []).append({**el, "value": f"[blank {len(cur.boxes)}]"})
            cur.bottom = max(cur.bottom, el["y"] + el["h"])
            last = el
        elif role in ("AXButton", "AXLink"):
            if role == "AXButton" and not _NO_TILE.fullmatch(name_of(el)):
                under_a_blank()
            if cur is not None:
                continue
            if role == "AXButton" and not _NO_TILE.fullmatch(name_of(el)) and len(name_of(el)) <= 120:
                if not tiles:
                    tile_buf, buf = buf, []
                elif buf:  # texts between two buttons: not one row of choices
                    joined, buf = buf, []
                    end_tiles()
                    tile_buf = joined
                tiles.append(el)
        elif role == "AXImage":
            pictures.append(el)
    end_tiles()
    good = []
    for it in items:
        if it.kind == "fill":
            parts, end = beside.get(id(it), []), max((b["y"] + b["h"] for b in it.boxes), default=0)
            it.core = f"{it.text} {_joined([p for p in parts if p['y'] < end])}".strip()
            it.text = f"{it.text} {_joined([p for p in parts if p['y'] < end or not (len(_words(p)) < 90 and (_GOOD.search(_words(p)) or _BAD.search(_words(p))))])}".strip()
        elif it.kind != "tiles":
            it.choices = [(_label(name, _joined(beside.get(id(at), []))), at) for name, at in it.choices]
        if it.kind != "fill" and len(it.choices) < (1 if it.kind == "many" else 2):
            continue
        if it.kind == "fill" and not (_ASKS.search(it.text) or it.number or _MATHS.search(it.text) or _in_a_sentence(it.text)):
            continue  # a field of a form
        if it.kind == "many" and not (_ASKS.search(it.text) or it.number):
            continue  # "Remember me"
        if len(re.sub(r"\[blank \d+\]|\W", "", it.text)) < 4:
            continue
        near = any(it.top - 20 <= _mid(p)[1] <= it.bottom + 20 and p["w"] > 24 and p["h"] > 16 for p in pictures)
        it.pictured = near or bool(_MATHS.search(it.text + " " + " ".join(c for c, _ in it.choices)))
        good.append(it)
    return good


# The reason comes first: 22 December, 87 made-up questions, the letter came before the working and was
# another one than the reason under it three times ("0.5 x 44.01 = 22.01 g", answer B: 44.01 g); this way never.
PROMPT = """Below {is_are} from a page on the user's screen (the user is practising). Solve {it}. Work it out step by step and check the result against the choices or by putting it in.
{questions}{picture}
{wrong}End your reply with these two lines for every question, in this order, and nothing after them:
WHY <number of the question>: <the solution in one or two short sentences, with the result>
ANSWER <number of the question>: <the letter of the choice that says this result, then its words, such as B) 12 cm; for "pick all that apply" only every right letter, such as A, C; for blanks no letter, but what to type in each, with | between them, so that the sentence around the blank reads right with it, only the value in plain text such as 5 or 3/4 or x^2+1, without its name or a unit that is already printed>
If a question cannot be solved because a part of it is missing, write ANSWER <number>: MORE"""


def written(items: list[Item]) -> str:
    rows = []
    for i, it in enumerate(items, 1):
        rows.append(f"Question {i}: {_HEAD_ONLY.sub('', it.text, count=1) or it.text}")
        if it.kind == "many":
            rows.append("(pick all that apply)")
        rows += [f"{'ABCDEFGHIJKLMNOP'[j]}) {c or '[no words]'}" for j, (c, _) in enumerate(it.choices[:16])]
        if it.boxes:
            rows.append(f"({len(it.boxes)} blank{'s' if len(it.boxes) != 1 else ''} to fill in)")
            rows += [f"(blank {j + 1} has to be one of: {' / '.join(names)})" for j, names in sorted(it.lists.items()) if names]
    return "\n".join(rows)


async def solve(provider, items: list[Item], shot: Frame | None, wrong: str = "", seconds: float = 280.0, tokens: int = 6000, harder: bool = False) -> dict[int, tuple[list[str], str]]:
    """{index of the item: ([letters] or [what to type], why)}; ["MORE"] when a part is missing.
    `harder`: a second look, with a deeper level of thinking (87 questions: twice the time, two more right)."""
    many = len(items) > 1
    picture, shots = "", []
    model = copy.copy(provider)
    if harder and getattr(model, "reasoning_effort", "") == "low":
        model.reasoning_effort = "medium"
    try:
        async with asyncio.timeout(seconds):
            if shot is not None and any(it.pictured for it in items):
                if getattr(model, "describes", False):
                    from .described import PROBLEM_PROMPT

                    if seen := await model.text_of([shot], PROBLEM_PROMPT):
                        picture = f"\nThe same part of the page, written out from a picture. It shows powers, fractions and figures better; the words above are surer for the rest:\n{seen}\n"
                elif getattr(model, "supports_images", False):
                    shots = [shot]
                    picture = "\nThe picture shows the same part of the page: read powers, fractions and figures there.\n"
            prompt = PROMPT.format(is_are=f"are {len(items)} questions" if many else "is a question", it="every one" if many else "it", questions=written(items), picture=picture, wrong=wrong + "\n" if wrong else "")
            said = "".join([c async for c in model.stream([Message("user", prompt)], images=shots, max_tokens=tokens)])
    except Exception:
        return {}
    return read_answers(said, items)


_LOW = str.maketrans("\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089", "0123456789")
_HIGH = str.maketrans("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b\u207a\u207f\u02e3", "0123456789-+nx")
_PARTS = {"\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4", "\u2153": "1/3", "\u2154": "2/3"}


def as_typed(value: str) -> str:
    """With the keys of a keyboard, as a box expects it: O2 for the solver's O with a small 2, x^2 for x with a raised one."""
    value = re.sub("[\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u207b\u207a\u207f\u02e3]+", lambda m: "^" + m[0].translate(_HIGH), value.translate(_LOW))
    value = re.sub(r"(\d?)([\u00bd\u00bc\u00be\u2153\u2154])", lambda m: f"{m[1]} {_PARTS[m[2]]}".strip(), value)
    return re.sub(r"\u221a\s*(?:\(([^()]*)\)|(\w+))", lambda m: f"sqrt({m[1] or m[2]})", value).replace("\u2212", "-").replace("\u00b7", "*")


def read_answers(said: str, items: list[Item]) -> dict[int, tuple[list[str], str]]:
    out: dict[int, tuple[list[str], str]] = {}
    whys = {int(m[1]): m[2].strip() for m in re.finditer(r"^\W*WHY\s*(\d+)\W*[:.]\s*(.+)$", said, re.M | re.I)}
    for m in re.finditer(r"^\W*ANSWER\s*(\d+)\W*?[:.]\s*(.+?)\s*$", said, re.M | re.I):
        n = int(m[1])
        if not 1 <= n <= len(items):
            continue
        it, value = items[n - 1], m[2].strip(" *`")
        if value.upper().startswith("MORE"):
            out[n - 1] = ["MORE"], ""
        elif it.kind == "fill":
            parts = [re.sub(r"^\$|\$$|^\w\s*=\s*(?=[-\u2212\d(])", "", plain_maths(p.strip(" *`"))).replace("\u2212", "-").strip() for p in value.split("|")]
            if len(parts) == 1 and len(it.boxes) > 1:
                parts = [p.strip(" ()") for p in value.strip("() ").split(",")]  # "(7, 3)" for two boxes
            parts = [m[1] if (m := re.match(r"\(?[A-P]\)\s+(\S.*)$", p)) else p for p in parts]  # "B) cosecant"
            for j, names in it.lists.items():
                if names and j < len(parts) and (k := _which(parts[j], names)) is not None:
                    parts[j] = names[k]
                elif names:
                    parts = []  # not in its list
                    break
            parts = [p if it.lists.get(j) else _not_twice(as_typed(p), j, it.text) for j, p in enumerate(parts)]
            if len(parts) == len(it.boxes) and all(parts):
                out[n - 1] = parts, whys.get(n, "")
        else:
            if it.kind == "many":  # "A, C", "A) mRNA, C) tRNA": not the "a" inside a choice
                letters = re.findall(r"(?:^|[,;&|]|\band\b)\W*([A-P])(?=\W*(?:$|[,;&|]|and\b)|[).:])", value)
            else:
                letters = re.findall(r"^\W*([A-Pa-p])(?![\w'])", value)
                said_words = _plain(re.sub(r"^\W*[A-Pa-p](?![\w'])\W{0,2}", "", value))
                same = [chr(65 + i) for i, (name, _) in enumerate(it.choices) if said_words and _plain(name) == said_words]
                if len(same) == 1:
                    letters = same  # its words are surer than its letter
            letters = [x for x in dict.fromkeys(x.upper() for x in letters) if ord(x) - 65 < len(it.choices)]
            if letters:
                out[n - 1] = letters, whys.get(n, "")
    return out


def _not_twice(value: str, j: int, text: str) -> str:
    """ "yield strength" for "is called the [blank 1] strength." is "yield"."""
    before, _, after = text.partition(f"[blank {j + 1}]")
    after = re.split(r"\[blank \d+\]", after)[0]
    words, said = re.findall(r"[^\W_]+", after.lower()), value.split()
    for n in range(min(len(said) - 1, len(words), 3), 0, -1):
        if [w.lower().strip(".,;") for w in said[-n:]] == words[:n]:
            return " ".join(said[:-n])
    # "x^2 + C" for "The answer is x^2 + [blank 1]"
    lead = _plain(re.split(r"\[blank \d+\]", before)[-1])
    for n in range(len(said) - 1, 0, -1):
        if len(first := _plain(" ".join(said[:n]))) > 1 and lead.endswith(first):
            return " ".join(said[n:])
    return value


def _which(want: str, names: list[str]) -> int | None:
    from .forms import pick_option

    plain = [_plain(n) for n in names]
    if plain.count(_plain(want)) == 1:
        return plain.index(_plain(want))  # "<" and ">" are no words
    if re.fullmatch(r"\W*[A-Z]\W*", want) and ord(want.strip("(). ")[0]) - 65 < len(names) and not any(n.strip().upper() == want.strip("(). ")[:1] for n in names):
        return ord(want.strip("(). ")[0]) - 65
    return pick_option(want, names)


@dataclass
class Sheet:
    exam: ex.Exam
    stage: str = "read"
    app: str = ""  # that was in front when it began
    stuck: bool = False  # the way on is a Submit that the user ruled out
    items: list[Item] = field(default_factory=list)  # being answered now
    answers: dict[str, tuple[list[str], str]] = field(default_factory=dict)
    tried: dict[str, int] = field(default_factory=dict)
    finished: set[str] = field(default_factory=set)
    entered: set[str] = field(default_factory=set)  # clicked or typed
    sent: dict[str, list[str]] = field(default_factory=dict)  # ... with these lines
    ran: int = 0  # how many lines had run before them
    heads: set[int] = field(default_factory=set)  # every "Question 5" that was on the screen
    theirs: set[int | None] = field(default_factory=set)  # answered before by the user
    wanted: list[int] = field(default_factory=list)  # the questions they named by number
    many: bool = False  # more than one question on the page
    before: Frame | None = None
    scrolls: int = 0
    ended: bool = False  # the page goes no further down
    wrong: list[str] = field(default_factory=list)  # answers that the page did not take
    waits: int = 0
    presses: int = 0  # of Next, without another question after it
    looks_down: int = 0  # scrolls to find the way to the next question
    sent_by: str = ""  # what the button said: the page may ask "are you sure?" with the same word
    opened: dict[tuple[str, int], int] = field(default_factory=dict)
    lists: dict[tuple[str, int], list[str]] = field(default_factory=dict)  # read once: (question, blank)
    open: tuple[str, int, str, dict] | None = None  # the list that is open: question, blank, the answer for it, its box


_NOTHING = re.compile(r"\W*(?:select(?: an? \w+| one)?|choose(?: an? \w+| one)?|please select|none|)\W*", re.I)
_GOOD = re.compile(r"\b(?:correct|great job|well done|excellent|nice (?:work|job)|good (?:job|work)|awesome|fantastic|way to go|you got it|that'?s right|right answer)\b", re.I)
_BAD = re.compile(r"\b(?:incorrect|not (?:quite )?(?:correct|right)|isn'?t (?:correct|right)|wrong|sorry|try again|not quite)\b", re.I)
_ON = re.compile(r"\W*(?:got it|ok(?:ay)?|next(?: (?:question|problem|exercise|page|part))?|go (?:on|to the next.*)|continue|keep going|close)\W*", re.I)
_UNANSWERED = re.compile(r"\b(?:unanswered|not (?:been )?answered|haven'?t answered|have not answered|incomplete|still blank|left blank|missing answers?|(?:questions?|items?) (?:left|remaining|remain|unsaved|not saved))\b", re.I)
_MORE_TRIES = re.compile(r"\W*(?:try again|retry|ok(?:ay)?|got it|close|try another.*)\W*", re.I)


class SheetSteps(Stages):
    """Part of Brain (loop.py), beside Steps."""

    _sheet: Sheet | None = None
    _reading_texts: list[dict] = []  # the page's texts, as last read
    _list_was: set[tuple] = frozenset()  # what was there before a list opened
    _page_area: tuple | None = None  # the window with the questions, when there are more windows
    _named_chat = ""  # "Gemini", when that is to answer

    async def _items_now(self, frame: Frame, fresh: bool = False) -> tuple[list[Item], list[dict]]:
        if fresh and self._reading is not None:
            self._reading = None  # the page changed on its own since
        controls = await self._controls_now(frame) or []
        controls = await self._whole(without_chat(controls, frame.width))
        self._reading_texts = [el for el in controls if el.get("role") == "AXStaticText" and all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
        e = self._sheet.exam if self._sheet is not None else None
        if self._named_chat:  # the chat beside the page has questions and a field of its own
            area = await self._exam_area(e or ex.Exam(1, False, via=self._named_chat), frame)
        else:
            wins = self._windows()
            area = tuple(wins[0]) if len(wins) > 1 else None
            if area is not None:
                chat = next((_mid(el) for el in controls if el.get("role") in ("AXTextField", "AXTextArea") and any(_CHAT_BOX.fullmatch(str(el.get(k) or "").strip()) for k in ("label", "title", "placeholder")) and inside(area, el)), None)
                # Gemini's window in front of the exam's: the questions are in the other one.
                area = (self._question_area(frame, chat) if chat else self._side_area(frame)) or area
        self._page_area = area
        wins = self._windows()
        if area is None and len(wins) == 1 and wins[0][1] > 0.1 * frame.height:
            area = tuple(wins[0])  # further down on the screen: its bar is there too
        items = read_items(controls, frame.width, frame.height, area)
        if self._sheet is not None and items:
            # 22 December: with "Question 3" and its first line scrolled away, it was solved once more.
            first = items[0]
            seen = [k for k in {*self._sheet.answers, *self._sheet.finished} if k != first.key and min(len(k), len(first.key)) >= 30]
            if first.key not in self._sheet.finished and not first.number and (same := [k for k in seen if k.endswith(first.key) or first.key.endswith(k)]):
                first.known = max(same, key=len)
            elif first.key not in self._sheet.finished and first.choices and (same := [k for k in self._sheet.finished if _a_part(first.key, k)]):
                first.known = same[0]  # 23 December: a few of its choices had gone off the screen, and it was answered again
        return items, controls

    @staticmethod
    def _sheet_doing(w: Sheet) -> str:
        """The stage in words: "Working out question 3"."""
        e, items = w.exam, w.items
        numbers = [it.number for it in items if it.number]
        one = which_question(e, numbers[0] if len(items) == 1 and numbers else None).split(" of ")[0]
        these = one if len(items) < 2 else f"questions {numbers[0]} to {numbers[-1]}" if len(numbers) == len(items) else f"{len(items)} questions"
        answers = "the answers" if w.many else "the answer"
        if w.stage == "read":
            return "Reading the questions" if w.many else f"Reading {which}" if (which := which_question(e)) else ""
        if w.stage in ("submit", "submit_scrolled"):
            return f"Submitting {answers}"
        if w.stage in ("next", "next_scrolled", "went_on"):
            return "" if w.many or len(e.done) >= e.count else "Going to the next question"
        return {
            "scrolled": "Reading the questions" if w.many else "",
            "lists": "Reading the choices" if any(box.get("role") == LIST for it in items for box in it.boxes) else "",
            "listed": "Reading the choices",
            "ask": f"Asking {e.via}",
            "wait": f"Waiting for {e.via}",
            "solve": f"Working out {these}" if these else "",
            "fill": f"Filling in {answers}",
            "pick": f"Filling in {answers}",
            "check": f"Filling in {answers}",  # a look of a second: the words would go to and fro
            "sent": f"Checking {answers}",
        }.get(w.stage, "")

    async def _work_sheet(self, frame: Frame, turn: int) -> str:
        w = self._sheet
        if w is None:
            if turn != 1 or self._exam is not None or self.exam_left is not None or not self._leads():
                return ""
            asked = ex.exam_request(self.task)
            if asked is None or ex.tells(self.task):
                return ""
            self._named_chat = ex.relay_to(self.task)
            items, _ = await self._items_now(frame)
            if not items or lettered(items):
                return ""  # lettered choices, or no question at all: exam.py
            w = self._sheet = Sheet(ex.Exam(*asked, via=self._named_chat), many=len(items) > 1, wanted=ex.numbered(self.task) if any(it.number for it in items) else [])
            self._log("sheet", questions=len(items), kinds=",".join(sorted({it.kind for it in items})))
        if w.stage == "over":
            return ""
        app = self.frontmost_app()
        if turn == 1:
            w.app = app or ""
        elif w.app and app and app != w.app and not self._named_chat:
            return self._sheet_over(w, f"I stopped, as {app} came in front of the page.")
        for _ in range(14):
            if self._stopping() or w.stage == "over":
                return ""
            await self._does(self._sheet_doing(w))
            line = await getattr(self, f"_sheet_{w.stage}")(w, self.ring.newest() or frame)
            if line is not None:
                return line
        return self._sheet_over(w, "I got stuck on this page.")

    def _heads_now(self, frame: Frame, known: set[int] = frozenset()) -> set[int]:
        """The numbers of the questions that the page names on this screen."""
        found = set()
        for el in self._reading_texts:
            said = str(el.get("value") or "").strip()
            if (m := re.fullmatch(r"(?:question|problem|exercise|item)\s*#?\s*(\d{1,3})\b(?!\s*(?:of|/)).{0,24}", said, re.I)) and 0.1 * frame.height < _mid(el)[1] < 0.95 * frame.height:
                found.add(int(m[1]))
        # A bare "5." in the column of the other numbers is a question too: one went in empty that way.
        bare = [(int(m[1]), el["x"]) for el in self._reading_texts if (m := re.match(r"#?(\d{1,3})[.)](?:\s|$)", _words(el).strip())) and 0.1 * frame.height < _mid(el)[1] < 0.95 * frame.height]
        columns = [x for n, x in bare if n in known]
        return found | {n for n, x in bare if any(abs(x - at) <= 14 for at in columns)}

    def _sheet_holes(self, w: Sheet) -> list[int]:
        """The questions that the page numbers, and that have no answer."""
        return sorted(w.heads - {d[0] for d in w.exam.done if d[1] != "?"} - w.theirs) if any(d[0] for d in w.exam.done) else []

    def _sheet_over(self, w: Sheet, end: str = "") -> str:
        w.stage = "over"
        if lost := [n for n in w.wanted if n not in {d[0] for d in w.exam.done}]:
            end = f"{end} I did not find question {' or '.join(map(str, lost))} here.".strip()
        elif w.many and w.exam.count == math.inf and w.exam.done and "still needs" not in end and (holes := [n for n in self._sheet_holes(w) if n not in {d[0] for d in w.exam.done}]):  # an unsolved one is named already
            end = f"{end} Question {' and '.join(map(str, holes))} still {'needs' if len(holes) == 1 else 'need'} an answer.".strip()
        return self._exam_over(w.exam, end)

    async def _sheet_read(self, w: Sheet, frame: Frame) -> str | None:
        e = w.exam
        if len(e.done) >= e.count:
            return self._sheet_over(w)
        items, controls = await self._items_now(frame, fresh=True)
        w.many = w.many or len(items) > 1
        w.heads |= {it.number for it in items if it.number}
        w.heads |= self._heads_now(frame, w.heads)
        left = [it for it in items if it.key not in w.finished]
        if w.wanted:  # "do questions 3 to 5"
            left = [it for it in left if it.number in w.wanted]
        if w.many and e.count == math.inf:
            for it in [x for x in left if x.picked and x.kind == "one"]:
                w.finished.add(it.key)  # the user had answered it
                w.theirs.add(it.number)
            left = [it for it in left if it.key not in w.finished]
        roof, floor = self._seen(frame, self._page_area)
        tall = floor - roof
        if len(left) > 1 and left[-1].bottom > floor - 0.1 * frame.height:
            left = left[:-1]  # it may go on below the screen
        elif left and left[0].bottom > floor - 0.12 * frame.height and left[0].top > roof + 0.3 * tall and not w.ended:
            return await self._sheet_scroll(w, frame, left[0].top - roof - round(0.18 * tall))
        if not left:
            if w.many and not w.ended and w.scrolls < SCREENS:
                return await self._sheet_scroll(w, frame, round(0.55 * tall))
            w.stage = "submit" if w.many and e.submits and e.done and e.count == math.inf else "next"
            return None
        if left[0].kind != "fill" and not w.ended and self._cut_below(left[0], controls, frame):
            # 23 December: with the right choice below the screen, the best one of those on it was picked.
            if left[0].top > roof + 0.2 * tall and w.scrolls < SCREENS:
                return await self._sheet_scroll(w, frame, left[0].top - roof - round(0.13 * tall))
            if left[0].kind == "many" or w.many:
                w.finished.add(left[0].key)
                e.done.append((left[0].number, "?", "", "", "It is longer than the screen, so I could not see all of it."))
                return await self._sheet_scroll(w, frame, round(0.55 * tall)) if w.many else None
            e.next_question(left[0].number)  # exam.py scrolls through a long question
            w.stage, self._exam, e.long = "over", e, True
            return ""
        w.items = left[: int(min(AT_ONCE, e.count - len(e.done)))]
        w.stage = "lists"
        return None

    def _cut_below(self, it: Item, controls: list[dict], frame: Frame) -> bool:
        """Whether it may have more choices below the screen: there is no room for one more, and nothing under the last."""
        ys = sorted({_mid(el)[1] for _, el in it.choices})
        if len(ys) < 2 or it.bottom + max(b - a for a, b in zip(ys, ys[1:], strict=False)) <= self._seen(frame, self._page_area)[1]:
            return False
        return not any(el.get("role") in ("AXButton", "AXLink") and _usable(el) and it.bottom <= _mid(el)[1] < frame.height and (ex.SUBMITS.fullmatch(name_of(el)) or _ON.fullmatch(name_of(el))) for el in controls)

    async def _sheet_lists(self, w: Sheet, frame: Frame) -> str | None:
        """What each list has to choose from: opened, read and closed, before anything is worked out."""
        for it in w.items:
            for j, box in enumerate(it.boxes):
                if box.get("role") != LIST:
                    continue
                if (it.key, j) not in w.lists:
                    w.lists[it.key, j] = []
                    w.open, w.before, w.stage = (it.key, j, "", box), frame, "listed"
                    self._list_was = {_spot(el) for el in await self._controls_now(frame) or []}
                    self._fresh_step()
                    return self._click(*_mid(box), frame, "the list")
                it.lists[j] = w.lists[it.key, j]
        w.stage = "ask" if w.exam.via else "solve"
        return None

    async def _sheet_listed(self, w: Sheet, frame: Frame) -> str | None:
        frame = await self._new_frame(w.before, 1.2, self._same_picture)
        self._reading = None
        key, j, _, box = w.open
        names = [name_of(el) for el in list_lines(await self._controls_now(frame) or [], box, frame.height, self._list_was)]
        names = [n for n in dict.fromkeys(names) if not _NOTHING.fullmatch(n)][:30]
        w.lists[key, j] = names
        self._log("sheet_list", choices=len(names))
        w.stage = "lists"
        self._fresh_step()
        return "press escape\nwait 250"

    async def _sheet_pick(self, w: Sheet, frame: Frame) -> str | None:
        """The list is open: the line of the answer, by its place, else by typing it."""
        frame = await self._new_frame(w.before, 1.2, self._same_picture)
        self._reading = None
        _, _, value, box = w.open
        shown = list_lines(await self._controls_now(frame) or [], box, frame.height, self._list_was)
        i = _which(value, [name_of(el) for el in shown])
        w.before, w.stage = frame, "check"
        self._fresh_step()
        self._placed = True
        if i is None:
            return f"type {quote(value)}\npress return"
        return self._click(*_mid(shown[i]), frame, name_of(shown[i]))

    async def _sheet_ask(self, w: Sheet, frame: Frame) -> str | None:
        """The questions as text into the chat beside the page (Gemini)."""
        e = w.exam
        spot = await self._chat_field(e, frame)
        if spot is None:
            if e.via != ex.SOME_CHAT:
                return self._sheet_over(w, f"I found no field to write to {e.via}. Open it beside the questions.")
            e.via, self._named_chat, w.stage = "", "", "solve"
            return None
        e.asked = ex.only_words(" ".join(written(w.items).split("\n"))) + (f" The answer {' or '.join(quote(x) for x in w.wrong)} was not taken." if w.wrong else "")
        e.waited, w.stage = time.monotonic(), "wait"
        return f"{self._into_chat(e, spot, frame)}\ntype {quote(e.asked + CHAT_LINE)}\npress return"

    async def _sheet_wait(self, w: Sheet, frame: Frame) -> str | None:
        """Until the chat has written its lines, and stands still."""
        e, last, same, found = w.exam, None, 0, {}
        while time.monotonic() < e.waited + CHAT_S and not self._stopping():
            await asyncio.sleep(1.0)
            read = await self.page_text() if self.page_text is not None else None
            if not read or not read[0]:
                continue
            reply = ex.chat_reply(read[0], e.asked)
            same, last = (same + 1 if reply and reply == last else 0), reply
            found = read_answers(_lines_apart(reply), w.items) if reply else {}
            busy = any(ex.CHAT_BUSY.fullmatch(b) for b in read[1])
            if same >= ((5 if busy else 1) if len(found) == len(w.items) else 12 if busy else 6):
                break  # a Stop button that stays does not hold up a reply that is all there
        self._log("sheet_chat", via=e.via, asked=len(w.items), answered=len(found), seconds=round(time.monotonic() - e.waited, 1))
        if not found:
            w.waits += 1
            if w.waits < 2:
                w.stage = "ask"
                return None
            return self._sheet_over(w, f"{e.via} gave no answer I could read.")
        w.waits = 0
        self._sheet_take(w, {i: (a, why or f"{e.via} says so.") for i, (a, why) in found.items()})
        return None

    async def _sheet_scroll(self, w: Sheet, frame: Frame, dy: int) -> str:
        w.before, w.stage, w.scrolls = frame, "scrolled", w.scrolls + 1
        return await self._window_scroll(w, frame, round(dy * 1000 / frame.height))

    async def _window_scroll(self, w: Sheet, frame: Frame, dy: int) -> str:
        """In the questions' own window: with a chat beside it, the middle of the screen is the chat's."""
        return await self._exam_scroll(w.exam, frame, dy) if len(self._windows()) > 1 else self._scroll(dy)

    async def _sheet_scrolled(self, w: Sheet, frame: Frame) -> str | None:
        frame = await self._new_frame(w.before, 1.2, self._same_picture)
        w.ended = not ex.moved(w.before, frame, None)
        w.stage = "read"
        return None

    async def _sheet_solve(self, w: Sheet, frame: Frame) -> str | None:
        top, bottom = max(0, min(it.top for it in w.items) - 30), min(frame.height, max(it.bottom for it in w.items) + 40)
        shot = ex.cut(frame, (0, top, frame.width, bottom - top)) if bottom - top > 60 else frame
        note = f"The page did not take {' or '.join(quote(x) for x in w.wrong)} as the answer: that is wrong, or was written in another form than it asks for. Read what the page says about the form.\n" if w.wrong else ""
        again = bool(w.wrong) or any(w.tried.get(it.key) for it in w.items)
        found = await solve(self.solver or self.provider, w.items, shot or frame, note, harder=again)
        self._sheet_take(w, found)
        return None

    def _sheet_take(self, w: Sheet, found: dict[int, tuple[list[str], str]]) -> None:
        for i, it in enumerate(w.items):
            if i in found and found[i][0] != ["MORE"]:
                w.answers[it.key] = found[i]
        self._log("sheet_solved", asked=len(w.items), answered=len(found))
        missing = [it for it in w.items if it.key not in w.answers]
        w.items = [it for it in w.items if it.key in w.answers]
        for it in missing:
            w.tried[it.key] = w.tried.get(it.key, 0) + 1
            if w.tried[it.key] > 1:  # else it is looked at once more, alone and longer
                w.finished.add(it.key)
                w.exam.done.append((it.number, "?", "", "", "I could not solve this one."))
        w.stage = "fill" if w.items else "read"

    async def _sheet_fill(self, w: Sheet, frame: Frame) -> str | None:
        """Every answer that is not on the page yet."""
        now, _ = await self._items_now(frame, fresh=True)
        there = {it.key: it for it in now}
        lines: list[str] = []
        for old in w.items:
            it = there.get(old.key) or next((x for x in now if x.number == old.number and x.kind == old.kind and len(x.choices) == len(old.choices) and x.number), None)
            if it is None or self._sheet_ok(it, w.answers[old.key][0]) or it.kind == "tiles" and old.key in w.entered:
                continue
            if w.tried.get(old.key, 0) >= 3:
                continue
            answer = w.answers[old.key][0]
            if new := self._sheet_lines(it, answer, frame):
                w.tried[old.key] = w.tried.get(old.key, 0) + 1
                w.entered.add(old.key)
                w.sent[old.key] = new
                lines += new
                continue
            j = next((j for j, box in enumerate(it.boxes) if box.get("role") == LIST and _plain(_in_box(box)) != _plain(answer[j])), None)
            if lines or j is None:
                continue
            if w.opened.get((old.key, j), 0) >= 2:
                w.tried[old.key] = 3
                continue
            w.opened[old.key, j] = w.opened.get((old.key, j), 0) + 1
            w.entered.add(old.key)
            w.open, w.before, w.stage = (old.key, j, answer[j], it.boxes[j]), frame, "pick"
            self._list_was = {_spot(el) for el in await self._controls_now(frame) or []}
            self._fresh_step()
            return self._click(*_mid(it.boxes[j]), frame, "the list")
        if lines:
            self._fresh_step()
            self._placed = True
            first = next((it for it in now if it.key == w.items[0].key), None)
            x, y = (int(v) for v in lines[0].split()[1:3])
            if first is not None and self._behind((x * frame.width // 1000, y * frame.height // 1000)):
                # The chat's window is in front: a click on the question brings the page forward first.
                lines = [f"click {x} {round((first.top + 8) * 1000 / frame.height)} {quote('the question')}", "wait 500", *lines]
            w.before, w.stage, w.ran = frame, "check", len(self._ran)
            return "\n".join(lines)
        w.stage = "check"
        w.before = None
        return None

    def _sheet_ok(self, it: Item, answer: list[str]) -> bool:
        if it.kind == "fill":
            return all(_plain(_in_box(b)) == _plain(a) for b, a in zip(it.boxes, answer, strict=False))
        if it.kind == "tiles":
            return False  # a tile seldom says that it is selected
        return sorted(it.picked) == sorted(ord(x) - 65 for x in answer)

    def _sheet_lines(self, it: Item, answer: list[str], frame: Frame) -> list[str]:
        def click(el: dict, name: str) -> str:
            x, y = _mid(el)
            label = " ".join(name.replace('"', "'").split())[:50]
            said = re.sub("[\"\u201c\u201d\u201e]", "'", label) or "answer"
            return f"click {round(x * 1000 / frame.width)} {round(y * 1000 / frame.height)} {quote(said)}"

        if it.kind == "fill":
            out = []
            for box, value in zip(it.boxes, answer, strict=False):
                if box.get("role") == LIST or _plain(box.get("value", "")) == _plain(value):
                    continue  # a list is opened by itself: _sheet_pick
                out.append(click(box, "answer box"))
                if str(box.get("value", "")).strip():
                    out += ["press cmd+a", "press delete"]
                out.append(f"type {quote(value)}")
            return out
        want = {ord(x) - 65 for x in answer}
        if it.kind == "many":
            return [click(el, c) for i, (c, el) in enumerate(it.choices) if (i in want) != is_on(el)]
        return [click(it.choices[i][1], it.choices[i][0]) for i in want]

    async def _sheet_check(self, w: Sheet, frame: Frame) -> str | None:
        if w.before is not None:
            frame = await self._new_frame(w.before, 1.0, self._same_picture)
        now, _ = await self._items_now(frame, fresh=True)
        there = {it.key: it for it in now}
        again = []
        ran = {c.as_written for c in self._ran[w.ran :]}
        for old in w.items:
            # 22 December: a click on a tile was refused, a tile does not say whether it is selected, and the question
            # passed for answered. What did not run was not entered.
            if any(x not in ran for x in w.sent.pop(old.key, [])):
                w.entered.discard(old.key)
            it = there.get(old.key)
            answer, why = w.answers[old.key]
            ok = old.key in w.entered if it is None or it.kind == "tiles" else self._sheet_ok(it, answer)
            if not ok and w.tried.get(old.key, 0) < 3:
                again.append(old)
                continue
            w.finished.add(old.key)
            if old.kind == "fill":
                w.exam.done.append((old.number, " and ".join(answer), "", "" if ok else "lost", why))
            else:
                texts = ", ".join(old.choices[ord(x) - 65][0] for x in answer)
                w.exam.done.append((old.number, ", ".join(answer), texts, "" if ok else "lost", why))
        self._log("sheet_checked", right=len(w.items) - len(again), again=len(again))
        if again:
            w.items, w.stage = again, "fill"
            return None
        if any(d[3] == "lost" for d in w.exam.done[-len(w.items) :]) and w.exam.submits:
            return self._sheet_over(w, "The page did not take what I entered, so I submitted nothing more. Enter it yourself, then say: go on.")
        w.stage = "submit" if w.exam.submits and not w.many else "read" if w.many else "next"
        return None

    def _sheet_button(self, controls: list[dict], names: re.Pattern, frame: Frame, avoid: re.Pattern | None = None, dialog: bool | None = None) -> tuple[int, int, str] | None:
        found = []
        for el in controls:
            name = name_of(el)
            if el.get("role") not in ("AXButton", "AXLink") or not _usable(el) or not names.fullmatch(name) or avoid and avoid.search(name):
                continue
            if dialog is not None and (el.get("layer") == "dialog") != dialog:
                continue
            x, y = _mid(el)
            if 0 < x < frame.width and 0.1 * frame.height < y < frame.height:
                found.append((el.get("layer") == "dialog", y, x, name))
        if not found:
            return None
        _, y, x, name = max(found)
        return x, y, name

    async def _sheet_submit(self, w: Sheet, frame: Frame) -> str | None:
        _, controls = await self._items_now(frame, fresh=True)
        whole = re.compile(r"\W*(?:submit(?: (?:quiz|exam|test|all|assignment|homework|attempt|answers?|all answers))?|finish(?: (?:quiz|attempt|assignment))?|turn in)\W*", re.I)
        hit = self._sheet_button(controls, whole if w.many else ex.SUBMITS, frame, None if w.many else ex.ENDS_ALL)
        if w.many:
            # 22 December, on a made-up page: a quiz went in with question 5 empty, as its tiles "0" and "1" were not read.
            open_ = self._sheet_holes(w)
            if open_ or any(d[1] == "?" for d in w.exam.done):
                which = f"Question {' and '.join(map(str, open_))}" if open_ else "One question"
                return self._sheet_over(w, f"I did not submit: {which} still needs an answer.")
        if hit is None:
            if not w.ended and w.scrolls < SCREENS:
                w.before, w.scrolls = frame, w.scrolls + 1
                w.stage = "submit_scrolled"
                return await self._window_scroll(w, frame, self._stride(700))
            return self._sheet_over(w, "I filled in the answers, but found no button to submit them.")
        w.before, w.stage, w.waits = frame, "sent", 0
        w.exam.submit_at, w.sent_by = hit[:2], hit[2]
        return self._click(*hit[:2], frame, hit[2])

    async def _sheet_submit_scrolled(self, w: Sheet, frame: Frame) -> str | None:
        frame = await self._new_frame(w.before, 1.2, self._same_picture)
        w.ended = not ex.moved(w.before, frame, None)
        w.stage = "submit"
        return None

    async def _sheet_sent(self, w: Sheet, frame: Frame) -> str | None:
        """What the page says about the answer; then on to the next question, or once more."""
        e = w.exam
        if w.before is not None:
            frame = await self._new_frame(w.before, 3.0, self._same_picture)
        items, controls = await self._items_now(frame, fresh=True)
        said = " ".join(str(el.get("value") or "") for el in controls if el.get("role") == "AXStaticText" and (el.get("layer") == "dialog" or not any(x.get("layer") == "dialog" for x in controls)))
        dialog = any(el.get("layer") == "dialog" for el in controls)
        last = e.done[-1] if e.done else None
        same = any(it.key in w.finished for it in items)
        bad, good = _BAD.search(said) is not None, _GOOD.search(_BAD.sub("", said)) is not None
        if w.many and dialog:
            if _UNANSWERED.search(said):
                return self._sheet_over(w, "I did not submit: the page says that something is not answered yet.")
            hit = self._sheet_button(controls, re.compile(rf"\W*(?:submit(?: quiz| anyway| (?:all|and finish|and end)\b.*)?|yes.*|ok|confirm.*|{re.escape(w.sent_by) or 'submit'})\W*", re.I), frame, dialog=True)
            if hit is not None and w.waits < 2 and ex.submits_too(self.task):
                w.waits += 1
                w.before = frame
                return self._click(*hit[:2], frame, hit[2])
        if w.many:
            return self._sheet_over(w, "The page asks something about it, so it may not be submitted yet." if dialog else "I submitted it." if not items else "")
        if dialog and not (bad or good):
            # 23 December: "Are you sure?" lay over the page, and the Next under it was clicked on and on.
            hit = self._sheet_button(controls, re.compile(rf"\W*(?:submit.*|yes.*|ok|confirm.*|{re.escape(w.sent_by) or 'submit'})\W*", re.I), frame, dialog=True)
            if hit is not None and w.waits < 2 and re.search(r"\b(?:sure|submit|check|final)\b", said, re.I) and not _UNANSWERED.search(said) and ex.submits_too(self.task):
                w.waits, w.before = w.waits + 1, frame
                return self._click(*hit[:2], frame, hit[2])
            if self._sheet_button(controls, _ON, frame, dialog=True) is None:
                return self._sheet_over(w, "The page asks something about it, so it may not be submitted yet.")
        if not (bad or good or dialog) and same and w.waits < 2:
            w.waits += 1
            w.before = frame
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5)
            return None
        went = "right" if good and not bad else "wrong" if bad else ""
        self._log("sheet_sent", went=went, dialog=dialog)
        if last is not None and went:
            e.done[-1] = (*last[:3], went, last[4])
        # 22 December, a page with one try: "Sorry, incorrect." and only "Next question" was left; it looked for the check button.
        one_try = not dialog and self._sheet_button(controls, ex.SUBMITS, frame, ex.ENDS_ALL) is None and self._sheet_button(controls, _ON, frame, ex.ENDS_ALL) is not None
        if bad and last is not None and same and len(w.wrong) < 2 and not one_try:
            hit = self._sheet_button(controls, _MORE_TRIES, frame, dialog=True) if dialog else None
            if hit is not None or not dialog:
                w.wrong.append(last[1] if not last[2] else f"{last[1]} ({last[2]})")
                e.done.pop()
                w.finished = {k for k in w.finished if k not in {it.key for it in items}}
                w.answers = {k: v for k, v in w.answers.items() if k in w.finished}
                w.tried.clear()
                w.opened.clear()
                w.entered.clear()
                w.stage, w.before = "read", frame
                return self._click(*hit[:2], frame, hit[2]) if hit else None
        w.wrong.clear()
        if len(e.done) >= e.count:
            return self._sheet_over(w)
        w.stage = "next"
        return None

    async def _sheet_next(self, w: Sheet, frame: Frame) -> str | None:
        e = w.exam
        if len(e.done) >= e.count or w.many:
            return self._sheet_over(w)
        items, controls = await self._items_now(frame, fresh=True)
        if not w.looks_down and any(it.key not in w.finished for it in items) and not any(el.get("layer") == "dialog" for el in controls):
            w.stage, w.ended, w.scrolls, w.presses = "read", False, 0, 0  # the page went on by itself
            return None
        hit = self._sheet_button(controls, _ON, frame, ex.ENDS_ALL)
        if hit is None and e.done and e.done[-1][0]:  # no Next, but a list of the questions beside the page
            hit = await self._question_link(frame, e.done[-1][0] + 1)
        if hit is None and w.waits < 4:
            w.waits += 1
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.0)
            return None
        if hit is None and not w.ended and w.looks_down < 4:
            w.looks_down, w.before, w.stage = w.looks_down + 1, frame, "next_scrolled"  # it is further down
            return await self._window_scroll(w, frame, self._stride(700))
        if hit is None and not e.submits and not ex.says_no_submit(self.task) and self._sheet_button(controls, ex.SUBMITS, frame, ex.ENDS_ALL):
            # MyLab Math: the next question comes after "Check answer". They asked for more than this one, and did not say no.
            e.submits, w.stage = True, "submit"
            return None
        if hit is None:
            stuck = self._sheet_button(controls, ex.SUBMITS, frame, ex.ENDS_ALL) if ex.says_no_submit(self.task) else None
            if stuck is not None:
                w.stuck = True  # it had just stopped after question 1 of 5
                return self._sheet_over(w, f"The page goes on only after {quote(stuck[2])}, and you said not to submit. Press it yourself and say: go on. Or say: submit each one.")
            return self._sheet_over(w, "" if e.count == math.inf else "I found no way to the next question.")
        w.presses += 1
        if w.presses > 3:
            return self._sheet_over(w, "That was the last question, or the page did not go on.")
        w.stage, w.before, w.waits = "went_on", frame, 0
        w.ended, w.scrolls, w.looks_down = False, 0, 0
        return self._click(*hit[:2], frame, hit[2])

    async def _sheet_next_scrolled(self, w: Sheet, frame: Frame) -> str | None:
        frame = await self._new_frame(w.before, 1.2, self._same_picture)
        w.ended = not ex.moved(w.before, frame, None)
        w.stage = "next"
        return None

    async def _sheet_went_on(self, w: Sheet, frame: Frame) -> str | None:
        frame = await self._new_frame(w.before, 3.0, self._same_picture)
        for _ in range(3):  # a slow page: Next pressed again would leave a question out
            items, _ = await self._items_now(frame, fresh=True)
            if not items or any(it.key not in w.finished for it in items) or self._stopping():
                break
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5)
            frame = self.ring.newest() or frame
        w.stage = "next"
        w.waits += 1
        return None


CHAT_S = 150.0
_CHAT_BOX = re.compile(r"\W*(?:ask (?:gemini|chatgpt|claude|copilot|perplexity|grok|anything|me anything|a question|a follow[- ]?up)|message (?:chatgpt|claude|copilot|gemini|grok)|(?:enter a prompt|send a message|how can i help|reply to claude|type a message)).{0,40}", re.I)


def without_chat(controls: list[dict], width: int) -> list[dict]:
    """The page, without a chat panel beside it. 22 December: "Gemini Hello! What can I help with?" was read as the end
    of the last question, and so the question looked like a new one after each reply."""
    for el in controls:
        if el.get("role") not in ("AXTextField", "AXTextArea") or not all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) or el["w"] > 0.55 * width:
            continue
        if not any(_CHAT_BOX.fullmatch(str(el.get(k) or "").strip()) for k in ("label", "title", "placeholder")):
            continue
        left, right = el["x"] - 50, el["x"] + el["w"] + 50
        if left > 0.4 * width:
            return [o for o in controls if o is el or not isinstance(o.get("x"), int) or _mid(o)[0] < left]
        if right < 0.6 * width:
            return [o for o in controls if o is el or not isinstance(o.get("x"), int) or _mid(o)[0] > right]
    return controls


CHAT_LINE = (
    " Solve every question above. Reply with one line for each and nothing else, exactly like this: ANSWER 1: the letter of the right choice,"
    " or what to type in the blank, with | between two blanks, plain text without LaTeX."
)


def _lines_apart(reply: str) -> str:
    """A page may give the chat's lines as one text."""
    return re.sub(r"\s*(?=\bANSWER\s*\d+\W*[:.])", "\n", reply, flags=re.I)


def _plain(text) -> str:
    return re.sub(r"\s", "", str(text)).replace("\u2212", "-").lower()
