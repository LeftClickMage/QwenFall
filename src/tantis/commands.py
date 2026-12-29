"""Line-command grammar, incremental parser and validation.

One command per line; a line is executed as soon as its newline arrives.

    move X Y            click X Y ["name"] [left|right|middle] [xN]   double X Y ["name"]
    drag X1 Y1 X2 Y2    scroll X Y DX DY                        type "text"
    press KEY[+KEY]     hold KEY | release KEY                  wait MS
    hold mouse [left|right|middle] | release mouse
    inspect X Y W H     say "short spoken reply"                done "summary"
    task add "..." | task activate ID | task done ID | note "..."
    point "Click the Apply button"   (hand one mouse step to the pointer lane)
    open "Safari" | open "Downloads"  (open or bring forward an app, or open a
                                       folder; the client resolves the name)
    copy X Y W H        (copy that part of the screenshot to the clipboard as
                         an image; the brain crops the frame, the client only
                         puts the picture on the clipboard)
    press #N | click #N  type #N "text"  focus #N   (act on element N of the
                                                     accessibility table)
    point X Y ["label"] | point #N ["label"]        (Guide: show, never act)
    circle X Y R    arrow X1 Y1 X2 Y2    highlight X Y W H    clear
    box, ellipse, line, stroke, step, label, card, text, pen, marker, erase,
    answer                                          (drawings and the answer
                                                     card on the overlay, see
                                                     draw.py; an `ink ` prefix
                                                     is accepted)

Coordinates are screenshot pixels. Element lines are valid only when the
parser has the element table the model was shown (`elements=`); the id must
be in it. They carry no coordinates: the client acts on the element itself. The parser is lenient with what models
actually write: bullets, numbering, backticks, code fences, commas between
numbers, `click(10, 20)` and smart quotes are accepted. Prose lines that do
not start with a verb are ignored (kept in `LineParser.prose`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Union

from . import draw
from .act.keys import MODIFIERS, normalize_key, parse_combo
from .open_links import link_error
from .plain_maths import plain_maths

# Every drawing verb (draw.py); the `ink ` prefix takes any of them.
INK_VERBS = draw.DRAW_VERBS
VERBS = {
    "move",
    "click",
    "double",
    "drag",
    "scroll",
    "type",
    "press",
    "hold",
    "release",
    "wait",
    "inspect",
    "say",
    "done",
    "task",
    "note",
    "point",
    "focus",
    "open",
    "quit",
    "ink",
    "copy",
} | INK_VERBS
VERB_ALIASES = {
    "doubleclick": "double",
    "double_click": "double",
    "dblclick": "double",
    "rightclick": "click",
    "right_click": "click",
    "mouse_move": "move",
    "hover": "move",
    "key": "press",
    "hotkey": "press",
    "keypress": "press",
    "sleep": "wait",
    "finish": "done",
    "write": "type",
} | draw.DRAW_ALIASES
# Commands that change the outside world (used by safety and timing).
# Element commands (internal verbs; the wire line is `press #N`, `type #N "..."`,
# `focus #N`). They act on an accessibility element by its id in the table.
ELEMENT_VERBS = {"el_press", "el_type", "el_focus"}
MAX_PRESSES = 999
REPEATED_KEYS = frozenset({"left", "right", "up", "down", "j", "l"})  # they move, and nothing else
MUTATING = {"click", "double", "drag", "type", "press", "hold", "scroll", "open", "quit", "copy"} | ELEMENT_VERBS
POINTER = {"move", "click", "double", "drag", "scroll", "inspect"}
# Mouse drawing in one turn, enforced by the brain where lines run (not only
# said in the prompt): at most this many strokes (a `drag` line, or a `hold
# mouse` ... `release mouse` path), and at most this many `move` points while
# the button is held. Past either, the rest of the turn is skipped (a release
# that lets go of a held button still runs) and the model goes on next turn.
MAX_STROKES_PER_TURN = 6
MAX_STROKE_POINTS = 40
# Rectangles of the screenshot: X Y W H.
RECT_VERBS = {"inspect", "highlight", "copy"}
# Guide mode shows, it never acts: `point X Y` (point_at), `point #N`
# (el_point), drawings and the answer card only draw on the client's overlay.
SHOW_VERBS = {"point_at", "el_point"} | draw.ALL_DRAW_VERBS
# Element-id lines the client resolves in its table (acting or not).
ELEMENT_REF_VERBS = ELEMENT_VERBS | {"el_point"} | draw.ELEMENT_DRAW_VERBS
# Lines with screenshot coordinates (grid conversion, stale checks).
COORD_VERBS = POINTER | {"point_at", "circle", "arrow", "highlight", "copy"}
# Everything Guide mode lets through. Anything else (including `open`) is
# refused in code (brain and client), so a verb added later is refused until
# it is listed here.
GUIDE_VERBS = {"say", "done", "note", "task", "wait", "inspect"} | SHOW_VERBS
STRING_VERBS = {"type", "say", "done", "note", "point", "open", "quit"}
# Apple's own apps, as macOS names them: without the "Apple" that people say.
_APPLES = (
    "TV Music Maps Notes Mail Calendar Photos Books News Podcasts Reminders Messages Stocks Weather Home Freeform Contacts"
    " Shortcuts Journal Games Passwords Phone Clock Calculator Preview"
).split()


def app_name(name: str) -> str:
    """ "Apple TV" -> "TV". The app was open, and "Quit Apple TV" said that no
    app by that name was (20 December). Every other name stays as it is."""
    first, _, rest = " ".join(name.split()).partition(" ")
    return next((a for a in _APPLES if a.lower() == rest.lower()), name) if first.lower() == "apple" else name


MAX_WAIT_MS = 10_000
MIN_COPY_PX = 8  # copy X Y W H: smaller than this is a slip, not a picture
MAX_TYPE_CHARS = 2_000
MAX_POINT_CHARS = 200
MAX_OPEN_CHARS = 200
MAX_LABEL_CHARS = 120
MAX_ELEMENT_ID = 100_000
_ELEMENT = re.compile(r"#(\d{1,6})\b(.*)$", re.S)


def quote(text: str) -> str:
    """Double-quoted, with the escapes `_unquote` (and the Swift parser) read."""
    s = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
    return f'"{s}"'


NAME_KEYS = ("title", "label", "placeholder", "help", "id")


def element_name(el: dict) -> str:
    """The element's visible name: title, label, placeholder, help (tooltip),
    then id."""
    for k in NAME_KEYS:
        v = el.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def element_role(el: dict) -> str:
    """AXButton -> button, AXTextField -> textfield."""
    r = str(el.get("role") or "")
    return (r[2:] if r.startswith("AX") else r).lower() or "element"


def element_describe(el: dict) -> str:
    """`button "Send"`; an unnamed element by its nearest named ancestor
    (`button in "Message actions"`). Untrusted app text, name capped at 80."""
    name = element_name(el)
    if name:
        return f"{element_role(el)} {quote(name[:80])}"
    ancestor = el.get("ancestor")
    if isinstance(ancestor, str) and ancestor.strip():
        return f"{element_role(el)} in {quote(ancestor.strip()[:80])}"
    return element_role(el)


def element_names(el: dict) -> list[str]:
    """Every name the element goes by, for the safety gate's name floor: all
    of title, label, placeholder, help and id (an icon button titled "🗑"
    may have id "delete-button"), and the nearest named ancestor when the
    element has no name of its own."""
    out = [v.strip() for k in NAME_KEYS if isinstance(v := el.get(k), str) and v.strip()]
    if not out and isinstance(a := el.get("ancestor"), str) and a.strip():
        out.append(a.strip())
    return out


def element_dialog(el: dict) -> str:
    """The title and text of the dialog, sheet or alert the element
    sits in (`Delete "Report 12"? This cannot be undone.`), or ""."""
    d = el.get("dialog")
    return d.strip() if isinstance(d, str) else ""


def command_element(cmd: "Command") -> dict | None:
    return cmd.args.get("element") if cmd.verb in ELEMENT_REF_VERBS else None


def element_text(cmd: "Command") -> str:
    """What an element id stands for: `button "Send"` (name capped at 80
    characters), or "" for other commands. Role and name come from the
    target app, so callers treat this as untrusted app text."""
    el = command_element(cmd)
    return element_describe(el) if el else ""


def describe_command(cmd: "Command") -> str:
    """The line plus what an element id stands for, for the confirmation pill
    and logs: `press #12 (button "Send")`."""
    if cmd.verb == "quit":
        return f"Quit {cmd.args['text']}"
    what = element_text(cmd)
    return f"{cmd.raw} ({what})" if what else cmd.raw


@dataclass
class Command:
    verb: str
    args: dict[str, Any]
    raw: str
    index: int = 0
    # The line as the model wrote it, when `raw` was rewritten (coordinates
    # converted from the model's grid). Shown back to that model.
    source: str | None = None
    # A model wrote this line in the reply to a turn. False for what the code wrote, which is never read as something else
    # (28 December: the code's own question for YouTube's Ask field was shown as the answer). `replace` keeps it.
    by_model: bool = field(default=False, compare=False)

    def summary(self) -> str:
        return self.raw

    @property
    def as_written(self) -> str:
        return self.source or self.raw


@dataclass
class Rejected:
    raw: str
    reason: str
    index: int = 0


Parsed = Union[Command, Rejected]

_PREFIX = re.compile(r"^\s*(?:[-*•>]+\s*|\d+[.)]\s+|`+)?")
_NUM = r"-?\d+(?:\.\d+)?"
# click X Y [options] "name" [options]
_CLICK_NAME = re.compile(r"""([^"']*)("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')([^"']*)$""", re.S)
_SMART = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'"})


def _unquote(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
        out, i = [], 0
        while i < len(s):
            ch = s[i]
            if ch == "\\" and i + 1 < len(s):
                nxt = s[i + 1]
                out.append({"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}.get(nxt, "\\" + nxt))
                i += 2
                continue
            out.append(ch)
            i += 1
        return "".join(out)
    return s


def _unterminated_quote(text: str) -> bool:
    """True when `text` opens a quote that never closes (a cut-off line)."""
    s = text.strip()
    if not s or s[0] not in "\"'":
        return False
    i = 1
    while i < len(s):
        if s[i] == "\\":
            i += 2
            continue
        if s[i] == s[0]:
            return False
        i += 1
    return True


def _clean(line: str) -> str:
    s = line.translate(_SMART).strip()
    s = _PREFIX.sub("", s, count=1)
    s = s.rstrip("`").strip()
    # click(10, 20) / click 10,20 -> click 10 20
    s = re.sub(r"^([A-Za-z_]+)\((.*)\)\s*;?$", r"\1 \2", s)
    return s


def _nums(tokens: list[str], n: int) -> list[int] | None:
    if len(tokens) < n:
        return None
    out = []
    for t in tokens[:n]:
        if not re.fullmatch(_NUM, t):
            return None
        value = float(t)
        if not -(2**31) <= value <= 2**31 - 1:
            return None
        out.append(round(value))
    return out


def _label(tail: str) -> str | None:
    """An optional quoted label after a point: "" when absent, None when the
    tail is not one short quoted string."""
    tail = tail.strip()
    if tail.startswith(":"):
        tail = tail[1:].strip()
    if not tail:
        return ""
    if not (len(tail) >= 2 and tail[0] in "\"'" and tail[-1] == tail[0]):
        return None
    text = " ".join(_unquote(tail).split())
    if len(text) > MAX_LABEL_CHARS or not text.isprintable():
        return None
    return text


def _element_line(verb: str, verb_raw: str, verb_word: str, rest: str, raw: str, index: int, elements) -> Parsed | None:
    """`press #N`, `click #N`, `type #N "text"`, `focus #N`, `point #N "label"`."""

    def bad(reason: str) -> Rejected:
        return Rejected(raw=raw, reason=reason, index=index)

    m = _ELEMENT.match(rest)
    if not m:
        return None if verb_word[0].isupper() else bad(f"{verb} needs #N (an element id from the table)")
    n, tail = int(m.group(1)), m.group(2).strip()
    if not 1 <= n <= MAX_ELEMENT_ID:
        return bad(f"no element #{n} in the table")
    text = None
    label = None
    if verb == "point":
        label = _label(tail)
        if label is None:
            return bad('point #N takes an optional quoted label: point #N "label"')
        kind = "el_point"
    elif verb in {"press", "click"}:
        if verb_raw in {"rightclick", "right_click"} or tail:
            return bad("press #N takes no options; use coordinates for right or multiple clicks")
        kind = "el_press"
    elif verb == "focus":
        if tail:
            return bad("focus #N takes no options")
        kind = "el_focus"
    else:
        if tail.startswith(":"):
            tail = tail[1:].strip()
        if not (len(tail) >= 2 and tail[0] in "\"'" and tail[-1] == tail[0]):
            return bad('type #N needs quoted text: type #N "text"')
        text = _unquote(tail)
        if not text:
            return bad("type needs text")
        if len(text) > MAX_TYPE_CHARS:
            return bad(f"type text longer than {MAX_TYPE_CHARS} chars")
        kind = "el_type"
    if elements is None:
        return bad("no element table this turn; use coordinates")
    el = elements.get(n)
    if not isinstance(el, dict):
        return bad(f"no element #{n} in the table")
    if kind not in {"el_focus", "el_point"} and el.get("enabled") is False:
        return bad(f"element #{n} is disabled")
    args: dict[str, Any] = {"el": n, "element": el, "table": getattr(elements, "table", None)}
    if kind == "el_point":
        args["label"] = label or element_name(el)[:MAX_LABEL_CHARS]
        line = f"point #{n}" + (f" {quote(label)}" if label else "")
    elif text is None:
        line = f"{'focus' if kind == 'el_focus' else 'press'} #{n}"
    else:
        args["text"] = text
        line = f"type #{n} {quote(text)}"
    return Command(kind, args, line, index, source=raw if raw != line else None)


def parse_line(
    line: str, *, width: int | None = None, height: int | None = None, index: int = 0, elements=None
) -> Parsed | None:
    """Parse one line. Returns None for blank lines and prose.

    `elements`: the element table the model was shown this turn (anything
    with `.get(n) -> dict`, optionally `.table` for its id). Without it,
    element lines are rejected so the model falls back to coordinates.
    """
    s = _clean(line)
    if not s or s.startswith("#") or s.startswith("//"):
        return None
    m = re.match(r"([A-Za-z_]+)\b(.*)$", s)
    if not m:
        return None
    verb = m.group(1).lower()
    rest = m.group(2).strip()
    verb_raw = verb
    verb = VERB_ALIASES.get(verb, verb)
    if verb not in VERBS:
        return None
    # A capitalised prose sentence like "Move the mouse to..." has no numbers;
    # treat verb lines that clearly aren't commands as prose, not errors.
    raw = s

    def bad(reason: str) -> Rejected:
        return Rejected(raw=raw, reason=reason, index=index)

    def in_bounds(x: int, y: int) -> bool:
        if width is None or height is None:
            return x >= 0 and y >= 0
        return 0 <= x < width and 0 <= y < height

    verb_word = m.group(1)
    if verb == "ink":
        sub = re.match(r"([A-Za-z_]+)\b(.*)$", rest)
        sub_verb = draw.DRAW_ALIASES.get(sub.group(1).lower(), sub.group(1).lower()) if sub else ""
        if sub_verb not in INK_VERBS:
            return None if verb_word[0].isupper() else bad("ink needs a shape: box, circle, arrow, line, pen, clear...")
        verb, rest = sub_verb, sub.group(2).strip()

    if verb == "focus" or (verb in {"press", "click", "type", "point"} and rest.startswith("#")):
        return _element_line(verb, verb_raw, m.group(1), rest, raw, index, elements)

    if verb == "point" and re.match(_NUM, rest):
        # Guide mode: show a place (the pointer overlay flies there with a label).
        pm = re.match(rf"({_NUM})[\s,]+({_NUM})(.*)$", rest, re.S)
        xy = _nums([pm.group(1), pm.group(2)], 2) if pm else None
        if xy is None:
            return bad('point needs X Y: point X Y "label"')
        if not in_bounds(*xy):
            return bad(f"point {xy[0]},{xy[1]} outside screenshot")
        label = _label(pm.group(3))
        if label is None:
            return bad('point X Y takes an optional quoted label: point X Y "label"')
        return Command("point_at", {"x": xy[0], "y": xy[1], "label": label}, raw, index)

    if verb in INK_VERBS:
        return draw.parse(verb, verb_word, rest, raw, index, in_bounds, (width, height), elements, Command)

    if verb in STRING_VERBS:
        quoted = len(rest) >= 2 and rest[0] in "\"'" and rest[-1] == rest[0]
        if not quoted and m.group(1)[0].isupper():
            return None  # "Type the query into..." is prose, not a command
        if rest.startswith(":"):
            rest = rest[1:].strip()
        if _unterminated_quote(rest):
            return bad("unterminated quoted string")
        text = _unquote(rest)
        if verb in {"type"} and not text:
            return bad("type needs text")
        if verb == "type" and len(text) > MAX_TYPE_CHARS:
            return bad(f"type text longer than {MAX_TYPE_CHARS} chars")
        if verb == "point" and not (text.strip() and len(text) <= MAX_POINT_CHARS and text.isprintable()):
            return bad(f"point needs one short instruction (1-{MAX_POINT_CHARS} printable chars)")
        if verb in ("open", "quit"):
            if not (text.strip() and len(text) <= MAX_OPEN_CHARS and text.isprintable()):
                return bad(f"{verb} needs an app, folder or link (1-{MAX_OPEN_CHARS} printable chars)")
            if verb == "open" and (error := link_error(text)):
                return bad(error)
            if (own := app_name(text)) != text:
                text = own
                raw = f"{verb} {quote(own)}"
        return Command(verb, {"text": text}, raw, index)

    if verb in {"click", "double"} and (m := _CLICK_NAME.match(rest)):
        # What the model says it clicks. It only helps the brain aim
        # (brain/aim.py): `raw`, the line that is sent, leaves it out.
        rest, name = f"{m[1]} {m[3]}", " ".join(_unquote(m[2]).split())
        name = name[:MAX_LABEL_CHARS] if name.isprintable() else ""
        named = {"name": name} if name else {}
        tokens = [t for t in re.split(r"[\s,]+", rest) if t]
        p = parse_line(f"{verb_raw} {' '.join(tokens)}", width=width, height=height, index=index)
        if not isinstance(p, Command):
            return Rejected(raw, p.reason, index) if p else None
        return Command(p.verb, {**p.args, **named}, format_command(p), index, source=raw)
    tokens = [t for t in re.split(r"[\s,]+", rest) if t]

    if verb in {"move", "double"}:
        xy = _nums(tokens, 2)
        if xy is None:
            return bad(f"{verb} needs X Y") if tokens and re.match(_NUM, tokens[0]) else None
        if not in_bounds(*xy):
            return bad(f"point {xy[0]},{xy[1]} outside screenshot")
        return Command(verb, {"x": xy[0], "y": xy[1]}, raw, index)

    if verb == "click":
        xy = _nums(tokens, 2)
        if xy is None:
            return bad("click needs X Y") if tokens and re.match(_NUM, tokens[0]) else None
        if not in_bounds(*xy):
            return bad(f"point {xy[0]},{xy[1]} outside screenshot")
        button = "right" if verb_raw in {"rightclick", "right_click"} else "left"
        count = 1
        for t in tokens[2:]:
            tl = t.lower()
            if tl in {"left", "right", "middle"}:
                button = tl
            elif re.fullmatch(r"x[1-3]", tl):
                count = int(tl[1:])
            else:
                return bad(f"unknown click option {t!r}")
        if not 1 <= count <= 3:
            return bad("click count must be 1-3")
        return Command("click", {"x": xy[0], "y": xy[1], "button": button, "count": count}, raw, index)

    if verb == "drag":
        v = _nums(tokens, 4)
        if v is None:
            return bad("drag needs X1 Y1 X2 Y2")
        if not (in_bounds(v[0], v[1]) and in_bounds(v[2], v[3])):
            return bad("drag point outside screenshot")
        return Command("drag", {"x1": v[0], "y1": v[1], "x2": v[2], "y2": v[3]}, raw, index)

    if verb == "scroll":
        v = _nums(tokens, 4)
        if v is None:
            return bad("scroll needs X Y DX DY")
        if not in_bounds(v[0], v[1]):
            return bad("scroll point outside screenshot")
        return Command("scroll", {"x": v[0], "y": v[1], "dx": v[2], "dy": v[3]}, raw, index)

    if verb == "inspect":
        v = _nums(tokens, 4)
        if v is None:
            return bad("inspect needs X Y W H")
        if v[2] <= 0 or v[3] <= 0:
            return bad("inspect needs positive W H")
        return Command("inspect", {"x": v[0], "y": v[1], "w": v[2], "h": v[3]}, raw, index)

    if verb == "copy":
        v = _nums(tokens, 4)
        if v is None:
            return bad("copy needs X Y W H")
        if v[2] < MIN_COPY_PX or v[3] < MIN_COPY_PX:
            return bad(f"copy needs W and H of at least {MIN_COPY_PX}")
        if not in_bounds(v[0], v[1]):
            return bad("copy region starts outside screenshot")
        return Command("copy", {"x": v[0], "y": v[1], "w": v[2], "h": v[3]}, raw, index)

    if verb == "press":
        if not tokens:
            return bad("press needs KEY[+KEY]")
        combo = parse_combo(rest.replace(" ", "")) if "+" in rest else parse_combo(tokens[0])
        if combo is None:
            return bad(f"unknown key in {rest!r}")
        if len(tokens) == 2 and re.fullmatch(r"x\d{1,4}", tokens[1].lower()):
            # `press l x132` goes 22 minutes on in a video. One command: 132 of
            # them would each wait for an answer.
            times = int(tokens[1][1:])
            if len(combo) != 1 or combo[0] not in REPEATED_KEYS or not 1 <= times <= MAX_PRESSES:
                return bad(f"press KEY xN: only {', '.join(sorted(REPEATED_KEYS))}, 1-{MAX_PRESSES} times")
            combo = combo * times
        return Command("press", {"keys": combo}, raw, index)

    if verb in {"hold", "release"}:
        if not tokens:
            return bad(f"{verb} needs KEY")
        if tokens[0].lower() == "mouse":
            # hold mouse [left|right|middle] / release mouse: press or release a
            # button at the current pointer (pair with move for drags).
            button = tokens[1].lower() if len(tokens) > 1 else "left"
            if button not in {"left", "right", "middle"}:
                return bad(f"unknown mouse button {tokens[1]!r}")
            return Command(verb, {"key": "mouse", "button": button, "modifier": False}, raw, index)
        key = normalize_key(tokens[0])
        if key is None:
            if verb == "release" and tokens[0].lower() == "all":
                return Command("release", {"key": "all"}, raw, index)
            return bad(f"unknown key {tokens[0]!r}")
        return Command(verb, {"key": key, "modifier": key in MODIFIERS}, raw, index)

    if verb == "wait":
        v = _nums(tokens, 1)
        if v is None:
            return bad("wait needs MS")
        if not 0 <= v[0] <= MAX_WAIT_MS:
            return bad(f"wait must be 0-{MAX_WAIT_MS} ms")
        return Command("wait", {"ms": v[0]}, raw, index)

    if verb == "task":
        sub, _, tail = rest.partition(" ")
        sub = sub.lower()
        if sub == "add":
            if _unterminated_quote(tail):
                return bad("unterminated quoted string")
            text = _unquote(tail)
            if not text:
                return bad("task add needs text")
            return Command("task", {"op": "add", "text": text}, raw, index)
        if sub in {"activate", "done"}:
            tid = tail.strip().strip('"')
            if not re.fullmatch(r"[0-9]{1,18}", tid):
                return bad(f"task {sub} needs a numeric ID")
            return Command("task", {"op": sub, "id": int(tid)}, raw, index)
        return bad("task needs add|activate|done")

    return None


# --------------------------------------------------------------- coordinates
# How a model writes X and Y. "pixels": screenshot pixels (the grammar's
# native space). "norm1000": a 0-1000 grid over the screenshot, x then y,
# used by Gemini and Qwen3-VL. Lines in "norm1000" are
# validated on the grid, then converted to the frame's pixels (the whole
# display or the app crop, whichever the frame is) and rewritten, so the
# safety gate, the logs and the client only ever see pixels.
PIXELS, NORM1000 = "pixels", "norm1000"
COORDINATE_SPACES = (PIXELS, NORM1000)
GRID = 1000


def grid_to_px(value: int, size: int) -> int:
    """0-1000 grid -> [0, size - 1] pixels (same rule as Gemini computer use)."""
    v = max(0, min(GRID - 1, value))
    return max(0, min(size - 1, int(v / GRID * size)))


def grid_len_to_px(value: int, size: int) -> int:
    """A width or height on the grid -> pixels, at least 1."""
    return max(1, round(max(0, min(GRID, value)) / GRID * size))


def format_command(cmd: Command) -> str:
    """Canonical line for a pointer command (used after a coordinate change)."""
    if cmd.verb in draw.ALL_DRAW_VERBS:
        return draw.format_line(cmd)
    a = cmd.args
    if cmd.verb in {"move", "double"}:
        return f"{cmd.verb} {a['x']} {a['y']}"
    if cmd.verb == "click":
        tail = f" {a['button']}" + (f" x{a['count']}" if a["count"] > 1 else "")
        return f"click {a['x']} {a['y']}{tail}"
    if cmd.verb == "drag":
        return f"drag {a['x1']} {a['y1']} {a['x2']} {a['y2']}"
    if cmd.verb == "scroll":
        return f"scroll {a['x']} {a['y']} {a['dx']} {a['dy']}"
    if cmd.verb in RECT_VERBS:
        return f"{cmd.verb} {a['x']} {a['y']} {a['w']} {a['h']}"
    if cmd.verb == "point_at":
        return f"point {a['x']} {a['y']}" + (f" {quote(a['label'])}" if a.get("label") else "")
    if cmd.verb == "circle":
        return f"circle {a['x']} {a['y']} {a['r']}"
    if cmd.verb == "arrow":
        return f"arrow {a['x1']} {a['y1']} {a['x2']} {a['y2']}"
    return cmd.raw


def grid_to_frame(cmd: Command, width: int, height: int) -> Parsed:
    """Convert a command written on the 0-1000 grid to frame pixels.

    Points, inspect and highlight sizes are scaled; a circle's radius is
    scaled by the mean of the frame's width and height (the grid stretches
    the two axes differently). Scroll amounts (DX DY) stay as they are, since
    the grammar defines them as an amount to scroll, not a place.
    """
    if cmd.verb in draw.ALL_DRAW_VERBS:
        return draw.to_frame(cmd, width, height)
    if cmd.verb not in COORD_VERBS:
        return cmd
    a = dict(cmd.args)
    for kx, ky in (("x", "y"), ("x1", "y1"), ("x2", "y2")):
        if kx in a:
            a[kx], a[ky] = grid_to_px(a[kx], width), grid_to_px(a[ky], height)
    if cmd.verb in RECT_VERBS:
        a["w"], a["h"] = grid_len_to_px(a["w"], width), grid_len_to_px(a["h"], height)
    if cmd.verb == "circle":
        a["r"] = grid_len_to_px(a["r"], round((width + height) / 2))
    out = Command(cmd.verb, a, cmd.raw, cmd.index, source=cmd.as_written)
    out.raw = format_command(out)
    return out


# A click whose options a small model dressed up: it copies the brackets of the
# grammar (`click 24 153 [left]`), quotes them (`"left" "x1"`) or adds a word
# (`left click`). The point is clear, so the click runs instead of being lost.
_CLICK_OPTIONS = re.compile(
    rf"""^(click)\s+({_NUM})[\s,]+({_NUM})[\s,]+((?:[\[("'|]*(?:left|right|middle|click|button|x[1-3N])[\])"'|.]*\s*)+)$""",
    re.I,
)


# A point the way the Qwen models are trained to write one, alone or after the
# command: `click {"point_2d": [412, 88], "label": "Archive"}`.
_POINT_2D = re.compile(
    rf"""^(?:(click|double)\s*)?[\[{{\s]*"point_2d"\s*:\s*\[\s*({_NUM})\s*,\s*({_NUM})\s*\]"""
    r"""(?:\s*,\s*"label"\s*:\s*"((?:[^"\\]|\\.)*)")?[\]}\s,]*$""",
    re.I,
)


# `click 724 186 "Bluetooth" toggle switch`: words about the control after its name.
_CLICK_EXTRA = re.compile(
    rf"""^((?:click|double)\s+{_NUM}[\s,]+{_NUM}[\s,]+"(?:[^"\\]|\\.)*")\s+([a-z][a-z ,.]*)$""", re.I
)


# `scroll 0 1000 200`, `scroll down`, `scroll {"point_2d": [500, 500]} 300`.
_SCROLL_LOOSE = re.compile(
    rf"""^scroll\b(?:[\s,:;()\[\]{{}}"'.=]|{_NUM}|\b(?:up|down|by|px|pixels|page|point_2d|x|y|dx|dy)\b)*$""", re.I
)


def tidy_scroll(line: str) -> str:
    """A small model's scroll with numbers missing, as `scroll X Y 0 DY` on the
    0-1000 grid. It means one thing only, and refusing it cost a whole task (19
    December: `scroll 0 1000 200` at every turn, and the page never moved)."""
    s = line.strip()
    if not _SCROLL_LOOSE.match(s) or re.match(rf"^scroll(?:[\s,]+{_NUM}){{4}}", s, re.I):
        return line
    nums = [round(float(n)) for n in re.findall(_NUM, re.sub("point_2d", "", s, flags=re.I))]
    x, y = nums[:2] if len(nums) > 2 else (GRID // 2, GRID // 2)
    dy = (nums[-1] if nums else 0) or 600
    if re.search(r"\bup\b", s, re.I):
        dy = -abs(dy)
    return f"scroll {max(0, min(GRID, x))} {max(0, min(GRID, y))} 0 {dy}"


def points_as_json(text: str) -> str:
    """Clicks in `text` as `_POINT_2D` has them: a model copies the form it
    sees in its own earlier steps."""

    def line(m: re.Match) -> str:
        name = f', "label": {m[4]}' if m[4] else ""
        return f'{m[1]} {{"point_2d": [{m[2]}, {m[3]}]{name}}}'

    return re.sub(
        rf"""\b(click|double) ({_NUM}) ({_NUM})(?: left)?(?: ("(?:[^"\\]|\\.)*"))?(?! (?:right|middle|x\d|"))""",
        line,
        text,
    )


# `click [480, 110]`, `click (480, 110) "Search"`: the bare list of the same form.
_POINT_LIST = re.compile(
    rf"""^(click|double)\s*[\[(]\s*({_NUM})\s*,\s*({_NUM})\s*[\])]\s*,?\s*(?:"([^"]*)")?\s*$""", re.I
)


def tidy_click(line: str) -> str:
    """`line` with its click options written plainly; any other line unchanged."""
    if m := _POINT_LIST.match(_clean(line)):
        return f"{m[1].lower()} {m[2]} {m[3]}" + (f' "{m[4]}"' if m[4] else "")
    if (m := _CLICK_EXTRA.match(_clean(line))) and not {"left", "right", "middle"} & set(m[2].lower().split()):
        return m[1]
    if m := _POINT_2D.match(_clean(line)):
        name = re.sub(r'[\\"]', "", m[4] or "").strip()
        return f"{(m[1] or 'click').lower()} {m[2]} {m[3]}" + (f' "{name}"' if name else "")
    m = _CLICK_OPTIONS.match(_clean(line))
    if m is None:
        return line
    if re.fullmatch(r'"[^"|]*"', m[4].strip()):
        return line  # a name: the answer "right" in a list was clicked with the right button (22 December)
    words = re.findall(r"\w+", m[4].lower())
    buttons = {w for w in words if w in {"left", "right", "middle"}}
    # All of them is the grammar line itself, copied: an ordinary click.
    button = buttons.pop() if len(buttons) == 1 else "left"
    count = next((w for w in words if re.fullmatch(r"x[2-3]", w)), "")
    return f"click {m[2]} {m[3]} {button} {count}".rstrip()


# A quoted line that may run over several lines, and its text so far.
_TEXT_LINE = re.compile(r'^(type|write|say|note|done|answer)\b\s*:?\s*"(.*)$', re.S | re.I)


# An answer's text as small models write it: code in it has quotes of its own.
_ANSWER_LINE = re.compile(r'^answer\b\s*:?\s*(".*")$', re.S | re.I)

_OPEN_ANSWER = re.compile(r'^answer\b\s*:?\s*"', re.I)
_OPEN_NOTE = re.compile(r'^note\b\s*:?\s*"', re.I)
_DONE_AFTER = re.compile(r'(?<!\\)"\s*done\s+"[^"]*"$', re.I)  # `done "..."` on the answer's own line

_CODE_STARTS = re.compile(r"(?:def|class|async def) \w+.*:\s*(?:#.*)?$|(?:import|from) \w[\w.]*(?: import .+)?$|@\w+")


def fence_code(text: str) -> str:
    """`text` with Python that stands between its lines put in a code block:
    outside one, the app shows it as a paragraph and its indentation is gone."""
    if "```" in text or not re.search(r"^(?:def|class|async def) .*:.*\n[ \t]+\S", text, re.M):
        return text
    out: list[str] = []
    code: list[str] = []

    def close() -> None:
        blank = len(code)
        while blank and not code[blank - 1].strip():
            blank -= 1
        if blank:
            out.extend(["```python", *code[:blank], "```", *code[blank:]])
        code.clear()

    for line in text.split("\n"):
        if len(code) > 1 and _open_string(code[-1]) and not _open_string(code[-1] + "\\n" + line):
            code[-1] += "\\n" + line  # one string, see join_strings
        elif _CODE_STARTS.match(line) or code and (not line.strip() or line[0] in " \t"):
            code.append(line)
        else:
            close()
            out.append(line)
    close()
    return "\n".join(out)


# Where code with braces (C, Java, JavaScript, Swift) starts: "char *join(const char *a) {", "struct node {".
_BRACES_START = re.compile(
    r"(?:[A-Za-z_][\w\s*&<>,:\[\]]*\([^;{}]*\)[\w\s:>-]*|(?:typedef |public )?(?:struct|class|enum)\b[^;(){}]*)\{"
)


def fence_braces(text: str) -> str:
    """The same as fence_code, for languages with braces."""
    if "```" in text or not any(map(_BRACES_START.match, text.split("\n"))):
        return text
    out: list[str] = []
    code: list[str] = []
    depth = 0
    for line in text.split("\n"):
        if depth or _BRACES_START.match(line) or re.match(r"#(?:include|define)\b", line):
            code.append(line)
            depth = max(0, depth + line.count("{") - line.count("}"))
        elif code and not line.strip():
            code.append(line)
        else:
            out += _block(code) + [line]
            code = []
    return "\n".join(out + _block(code))


def _block(code: list[str]) -> list[str]:
    n = len(code)
    while n and not code[n - 1].strip():
        n -= 1
    return ["```", *code[:n], "```", *code[n:]] if n else code


_COMMAND_LINE = re.compile(r"(?:note|done|say|answer|click|double|type|press|scroll|drag|open|wait)\b")


def plain_answer(reply: str) -> Command | None:
    """The `answer` for a reply that is one, with its code in a code block, but
    was not written as a command, or only its first words were (`answer "Here is
    the function:"` with the code below it). Other commands are left out."""
    parts = reply.split("```")
    if len(parts) < 3 or not len(parts) % 2 or "\n" not in parts[1].strip():
        return None
    for n in range(0, len(parts), 2):
        lines = [_ANSWER_LINE.sub(lambda m: _unquote(m[1]), x.strip()) for x in parts[n].split("\n")]
        parts[n] = "\n".join(x for x in lines if not _COMMAND_LINE.match(x))
    text = declare_first("```".join(parts).strip())
    shown = parse_line("answer " + quote(text)) if len(text) <= draw.MAX_ANSWER else None
    return shown if isinstance(shown, Command) else None


def _open_string(line: str) -> bool:
    """A string starts in this line of code and does not end in it."""
    quote_, i = "", 0
    while i < len(line):
        c = line[i]
        if quote_:
            i += c == "\\"
            quote_ = "" if c == quote_ else quote_
        elif c == "#":
            return False
        elif c in "\"'":
            quote_ = c
        i += 1
    return bool(quote_)


def join_strings(text: str) -> str:
    """Code blocks of `text` with strings in one piece: in a one-line answer
    the \\n of '\\n' arrives as a line break, which splits the string."""
    parts = text.split("```")
    for n in range(1, len(parts), 2):
        if '"""' in parts[n] or "'''" in parts[n]:
            continue
        lines = parts[n].split("\n")
        out = lines[:1]
        for line in lines[1:]:
            whole = out[-1] + "\\n" + line
            if len(out) > 1 and _open_string(out[-1]) and not _open_string(whole):
                out[-1] = whole
            else:
                out.append(line)
        parts[n] = "\n".join(out)
    return "```".join(parts)


_C_FUNCTION = re.compile(
    r"^((?:(?:static|inline|const|unsigned|signed|long|short|struct)\s+)*"
    r"(?:void|int|char|float|double|long|short|unsigned|bool|size_t|u?int\d+_t|struct \w+)\b[\s*]*"
    r"\b(\w+)\s*\([^(){};=]*\))\s*\{",
    re.M,
)


def declare_first(text: str) -> str:
    """C code blocks of `text` that compile also when a helper function stands
    below the one that calls it: models write it there, told or not."""
    parts = text.split("```")
    for n in range(1, len(parts), 2):
        functions = list(_C_FUNCTION.finditer(parts[n]))
        missing = [
            f[1] + ";"
            for f in functions[1:]
            if re.search(rf"\b{f[2]}\s*\(", parts[n][functions[0].end() : f.start()])
            and not re.search(rf"^\w[^\n{{}}=]*\b{f[2]}\s*\([^{{}}]*?\)\s*;", parts[n][: f.start()], re.M)
        ]
        if missing:
            at = functions[0].start()
            parts[n] = parts[n][:at] + "\n".join(missing) + "\n\n" + parts[n][at:]
    return "```".join(parts)


def tidy_answer(line: str) -> str:
    """`line` with its text quoted properly, when it is an `answer` whose text
    has plain quotes in it (print("hi")), has every line break escaped twice,
    has code outside a code block, or is too long. Any other line unchanged."""
    s = _DONE_AFTER.sub('"', _clean(line))
    m = _ANSWER_LINE.match(s)
    if m is None:
        return line
    line = s
    # Before the quotes are read: "\\nabla" must not become a line break.
    if (maths := plain_maths(m[1])) != m[1]:
        line = "answer " + maths
        m = _ANSWER_LINE.match(line) or m
    text = _unquote(m[1])
    twice = "\n" not in text and text.count("\\n") > 1
    if twice:
        text = _unquote(f'"{text}"')
    fenced = declare_first(join_strings(fence_braces(fence_code(text))))
    changed, text = twice or fenced != text, fenced
    if not changed and len(text) <= draw.MAX_ANSWER and not isinstance(draw.tokens(m[1]), draw.Bad):
        if isinstance(parse_line(line), Command):
            return line
    if len(text) > draw.MAX_ANSWER:
        text = text[: draw.MAX_ANSWER - 1].rstrip() + "…"
    return "answer " + quote(text)


def words_as_answer(reply: str) -> Command | None:
    """The `answer` for a long reply that has its words in a `note`, or in no
    command at all. Better than nothing: the user would see none of it."""
    kept = []
    for line in reply.strip().split("\n"):
        if m := re.match(r'^\s*(?:note|say)\b\s*:?\s*"(.*)$', line, re.I):
            kept.append(_unquote('"' + m[1].removesuffix('"') + '"'))
        elif not _COMMAND_LINE.match(line.strip()):
            kept.append(line)
    text = "\n".join(kept).strip().removesuffix('"')
    shown = parse_line(tidy_answer("answer " + quote(text))) if text else None
    return shown if isinstance(shown, Command) else None


def _quotes(text: str) -> int:
    """Double quotes in `text` that no backslash escapes."""
    return len(re.findall(r'(?<!\\)(?:\\\\)*"', text))


# answer ## How to pick the size: a heading, with the text on the lines below it and no quote around them.
_HEADED = re.compile(r"answer:?\s+(#{1,4}\s+[^\"].*|[^\"'\s][^\"]{2,80}:)$", re.I)


def _escaped(text: str) -> str:
    return re.sub(r'(?<!\\)"', r'\"', text)


@dataclass
class LineParser:
    """Feed streamed text; get complete, validated commands back immediately.

    Small models write an essay the way it reads: one opening quote, then
    paragraphs on their own lines. That text is taken as meant, a `type` per
    paragraph as each one is finished, so it goes in while the model writes.

    `width`/`height` are the frame's pixel size. With `space="norm1000"` the
    model's numbers are read on a 0-1000 grid and converted to that size.
    """

    width: int | None = None
    height: int | None = None
    buffer: str = ""
    count: int = 0
    in_fence: bool = False
    prose: list[str] = field(default_factory=list)
    space: str = PIXELS
    elements: Any = None  # the element table shown to the model this turn
    # Quoted text still open: its verb, the quotes seen, the paragraph waiting
    # for the next one, the line breaks after it, and whether any went out.
    _verb: str = ""
    _seen: int = 0
    _part: str = ""
    _breaks: int = 0
    _sent: bool = False
    _bare: bool = False  # an answer that was begun without a quote

    def __post_init__(self) -> None:
        if self.space not in COORDINATE_SPACES:
            raise ValueError(f"unknown coordinate space {self.space!r}; use one of {COORDINATE_SPACES}")
        if self.space == NORM1000 and not (self.width and self.height and self.width > 0 and self.height > 0):
            # Without the frame size, grid points cannot be converted and
            # would reach the client as if they were pixels.
            raise ValueError(f"{NORM1000} needs the frame width and height, got {self.width}x{self.height}")

    def feed(self, chunk: str) -> list[Parsed]:
        self.buffer += chunk
        out: list[Parsed] = []
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            out.extend(self._text(line) if self._verb else self._start(line))
        return out

    def flush(self) -> list[Parsed]:
        line, self.buffer = self.buffer, ""
        if not self._verb:
            if not _OPEN_ANSWER.match(_clean(line)) or not isinstance(parse_line(line), Rejected):
                return self._long(line) if line.strip() else []
            # An answer on one line that was cut off before its closing quote.
            out = self._start(line)
            if not self._verb:
                return out
            return self._cut_answer()
        if line.strip():
            out = self._text(line)
            if not self._verb:
                return out
            if self._verb == "answer":
                return [*out, *(self._end() if self._bare else self._cut_answer())]
            # The reply ended inside this paragraph (the model's length limit).
            cut, self._part, self._verb = self._part, "", ""
            self.count += 1
            why = "your text was cut off here; go on from this paragraph and do not write the earlier ones again"
            return [*out, Rejected(cut[:80], why, self.count - 1)]
        return self._end()

    def _start(self, line: str) -> list[Parsed]:
        self._bare = False
        if m := _HEADED.match(line.translate(_SMART).strip()):  # 29 December: only "How to pick the plot size" was shown, its steps were lost
            self._verb, self._part, self._seen, self._breaks, self._sent, self._bare = "answer", _escaped(m[1]), 0, 1, False, True
            return []
        m = _TEXT_LINE.match(_clean(line))
        closed = m and m[2].endswith('"') and not m[2].endswith('\\"')
        if m is None or closed:
            return self._long(line)
        if _quotes(m[2]) % 2 and (m[1].lower() != "answer" or isinstance(parse_line(line), Command)):
            return self._long(line)  # closed, with options after the text
        self._verb, self._part, self._seen, self._breaks, self._sent = m[1].lower(), m[2], 1 + _quotes(m[2]), 1, False
        return []

    def _text(self, line: str) -> list[Parsed]:
        """One more line of open text, or the command that shows it had ended."""
        text = line.translate(_SMART).strip()
        if not text:
            self._breaks += 1
            return []
        answer = self._verb == "answer"
        in_code = answer and self._part.count("```") % 2 == 1
        if self._is_command(text) and (not in_code or text.lower().startswith("done")):
            return self._end() + self._start(line)
        if answer:
            text = line.translate(_SMART).rstrip()  # the indentation is part of the code
            if in_code:
                text = text.replace("\\n", "\\\\n")  # a \n in a string of that code, not a line break
            if self._bare:
                text = _escaped(text)
        out = []
        if self._verb in ("type", "write"):
            out = self._send("\\n" * self._breaks)
            self._part = text
        else:
            self._part += "\\n" * self._breaks + text
        self._breaks = 1
        if self._bare:
            return out  # it ends with the next command, or with the reply
        self._seen += _quotes(text)
        # Code may have an odd number of quotes ('"'), so its closing fence decides.
        fences = self._part.count("```") if answer else 0
        ended = fences % 2 == 0 if fences else self._seen % 2 == 0
        if text.endswith('"') and not text.endswith('\\"') and ended:
            self._part = self._part[:-1]
            out += self._send("")
            self._verb = ""
        return out

    def _send(self, breaks: str) -> list[Parsed]:
        self._sent = True
        return self._long(f'{self._verb} "{self._part}{breaks}"') if self._part or breaks else []

    def _cut_answer(self) -> list[Parsed]:
        """Nothing can go on from a cut-off answer later: show what there is."""
        if self._part.count("```") % 2:
            self._part = self._part.rpartition("\\n")[0] + "\\n```"  # without the half line of code
        elif not self._part.endswith('"'):
            self._part = self._part.rstrip("\\") + "…"
        return self._end()

    @property
    def writing(self) -> bool:
        """In the middle of a long text, not between short command lines: the
        same click many times in a row is a plan, not a reply gone wrong."""
        return bool(self._verb) or len(self.buffer) >= 200

    @property
    def open_note(self) -> int:
        """The length of the `note` the model is still writing, 0 for none."""
        if self._verb == "note":
            return len(self._part) + len(self.buffer)
        return len(self.buffer) if not self._verb and _OPEN_NOTE.match(_clean(self.buffer)) else 0

    def drop_tail(self, n: int) -> None:
        """Forget the last `n` characters that were fed, as far as they have not gone out."""
        kept = len(self.buffer) - n
        if kept < 0 and self._verb == "answer":
            self._part = self._part[:kept]
        self.buffer = self.buffer[: max(0, kept)]

    def _end(self) -> list[Parsed]:
        """The text stopped without its closing quote. Whole paragraphs are
        fine; a single line is the cut-off line it always was."""
        verb, part = self._verb, self._part
        self._verb = ""
        if not self._sent and verb != "answer":
            return self._line(f'{verb} "{part}')
        return self._line(f'{verb} "{part.removesuffix(chr(34))}"')

    def _is_command(self, text: str) -> bool:
        p = parse_line(text, width=GRID + 1, height=GRID + 1, elements=self.elements)
        if not isinstance(p, Command):
            return False
        # "open doors were..." is prose; `open "Notes"` is a command.
        words = _clean(text).split(None, 1)
        return p.verb not in STRING_VERBS or (len(words) > 1 and words[1][0] in "\"'")

    def _long(self, line: str) -> list[Parsed]:
        """A line; a `type` over the length limit goes in as several, split
        between paragraphs only, so no line of it is ever checked in halves."""
        if (
            len(line) <= MAX_TYPE_CHARS
            or not (m := _TEXT_LINE.match(_clean(line)))
            or m[1].lower() not in ("type", "write")
        ):
            return self._line(line)
        if not m[2].endswith('"'):
            return self._line(line)
        parts, text = [], ""
        for piece in re.findall(r"(?:(?!\\n).)+(?:\\n)*|(?:\\n)+", m[2][:-1]):
            if text and len(text) + len(piece) > MAX_TYPE_CHARS:
                parts.append(text)
                text = ""
            text += piece
        return [p for t in [*parts, text] for p in self._line(f'{m[1]} "{t}"')]

    def _line(self, line: str) -> list[Parsed]:
        stripped = line.strip()
        if stripped.startswith("```"):
            self.in_fence = not self.in_fence
            rest = stripped.lstrip("`").strip()
            # ```text  -> language tag, ignore; ```click 1 2``` -> command
            if not rest or re.fullmatch(r"[A-Za-z0-9_-]+", rest) and rest.lower() not in VERBS:
                return []
            line = rest
        from .skips import skip_lines  # it reads instant.py, which reads this module

        if (keys := skip_lines(line)) is not None:
            return [p for k in keys for p in self._line(k)]
        line = tidy_answer(tidy_click(line))
        if self.space == NORM1000:
            # Validate on the grid (0..1000 inclusive), then convert.
            p = parse_line(tidy_scroll(line), width=GRID + 1, height=GRID + 1, index=self.count, elements=self.elements)
            if isinstance(p, Command):
                p = grid_to_frame(p, self.width, self.height)
        else:
            p = parse_line(line, width=self.width, height=self.height, index=self.count, elements=self.elements)
        if p is None:
            if stripped:
                self.prose.append(stripped)
            return []
        self.count += 1
        return [p]


def parse_all(
    text: str, *, width: int | None = None, height: int | None = None, space: str = PIXELS, elements=None
) -> list[Parsed]:
    p = LineParser(width=width, height=height, space=space, elements=elements)
    return p.feed(text) + p.flush()


def coordinate_space(provider, override: str | None = None) -> str:
    """The space a planner writes coordinates in: `override` (config) when it
    names a space, else the provider's own `coordinate_space`, else pixels."""
    if override and override != "auto":
        if override not in COORDINATE_SPACES:
            raise ValueError(f"unknown coordinate space {override!r}; use auto or one of {COORDINATE_SPACES}")
        return override
    space = getattr(provider, "coordinate_space", PIXELS)
    return space if space in COORDINATE_SPACES else PIXELS


def model_space(model: str) -> str:
    """Convention by model id, for adapters that serve many vendors' models."""
    model = model.lower()
    # Qwen3-VL and Qwen3.5 use relative coordinates. Qwen2.5-VL uses pixels.
    name = model.rsplit("/", 1)[-1]
    if re.match(r"qwen3(?:-vl|\.[5-9])(?:$|[:-])", name):
        return NORM1000
    return NORM1000 if "gemini" in model else PIXELS
