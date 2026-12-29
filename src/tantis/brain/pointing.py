"""Where on the screen the thing that was asked for is, from one look at the app (PointLook.swift).

In this order: a control that Accessibility names; an item of the menu bar, shown at the title of its menu; a word that
the window shows, for the apps that draw their own window; an icon whose place is known (brain/point_icons.py). A name
has to be the same, not alike: a mark on the wrong thing is worse than "I don't see it" (28 December 2026). Nothing here
asks a model, and nothing is clicked."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field, replace

from . import point_icons
from .point_places import ALIASES, BLENDER_WORKSPACES, COMMON, DRAWN, LIVES, RESOLVE_PAGES

Rect = tuple[int, int, int, int]


@dataclass
class Look:
    app: str = ""  # as the app calls itself; "" when it does not run
    front: bool = True
    elements: list[dict] = field(default_factory=list)
    menus: list[dict] = field(default_factory=list)
    words: list[dict] = field(default_factory=list)
    windows: list[list[int]] = field(default_factory=list)
    picture: bytes = b""
    picture_rect: list[int] = field(default_factory=list)
    stamp: str = ""
    warming: bool = False  # the words are not read yet: macOS is getting text recognition ready

    @classmethod
    def read(cls, data: dict) -> "Look":
        def dicts(key):
            return [e for e in data.get(key) or [] if isinstance(e, dict) and all(type(e.get(k)) is int for k in "xywh")]

        pic = data.get("picture")
        return cls(
            app=str(data.get("app") or ""),
            front=data.get("front") is True,
            elements=dicts("elements"),
            menus=dicts("menus"),
            words=dicts("words"),
            windows=[w for w in data.get("windows") or [] if isinstance(w, list) and len(w) == 4],
            picture=base64.b64decode(pic) if isinstance(pic, str) and pic else b"",
            picture_rect=list(data.get("picture_rect") or []),
            stamp=str(data.get("stamp") or ""),
            warming=data.get("warming") is True,
        )

    def window(self) -> list[int]:
        """The largest of its windows: where "at the bottom" is counted from."""
        return max(self.windows, key=lambda w: w[2] * w[3]) if self.windows else [0, 0, 0, 0]


@dataclass
class Spot:
    rect: Rect
    name: str  # as the screen writes it
    source: str  # control, menu, words, place
    path: str = ""  # "Edit > Preferences…" for a menu item
    keys: str = ""  # its shortcut
    disabled: bool = False
    nth: int = 0  # of a row of known buttons, counted from the left
    of: str = ""  # what that row is


@dataclass
class Found:
    spots: list[Spot]
    covered: bool = False  # only under another app's window

    def __bool__(self) -> bool:
        return bool(self.spots)


ROLE_NOUNS = {
    "button": {"AXButton", "AXCheckBox", "AXRadioButton", "AXMenuButton", "AXPopUpButton", "AXDisclosureTriangle"},
    "tab": {"AXRadioButton", "AXTab", "AXButton"},
    "field": {"AXTextField", "AXSearchField", "AXComboBox", "AXTextArea"},
    "box": {"AXTextField", "AXSearchField", "AXComboBox", "AXTextArea", "AXCheckBox", "AXPopUpButton"},
    "checkbox": {"AXCheckBox"},
    "slider": {"AXSlider"},
    "menu": {"AXMenuButton", "AXPopUpButton", "AXMenuBarItem", "AXMenuItem"},
}
# Text that stands on the screen may be a control's name, or not. These say what is pressed.
PRESSABLE = {"AXButton", "AXCheckBox", "AXRadioButton", "AXMenuButton", "AXPopUpButton", "AXDisclosureTriangle", "AXTab", "AXTextField", "AXSearchField", "AXComboBox", "AXSlider", "AXLink", "AXMenuItem", "AXColorWell", "AXIncrementor", "AXTextArea"}
ROWS = {"AXRow", "AXCell", "AXStaticText", "AXImage", "AXGroup", "AXHeading"}
_TRAILING_NOUN = re.compile(r"\s+(?:button|tab|menu|icon|option|setting|tool|panel|pane|page|workspace|field|box|toggle|switch|checkbox|slider|dropdown|drop down|drop-down|bar|command|control|item|thing|section|window)s?$")
_WHAT_IT_DOES = re.compile(r"^(?:to )?(?:go to|get to|open|see|show|find|add|make|turn on|enable|use|access|bring up|press|click)\s+(?:the |a |an )?")


def norm(name: str) -> str:
    """One way to write a name: no case, no dots at the end, no shortcut in brackets, no article."""
    s = str(name or "").casefold().replace("’", "'").replace("…", "").replace("...", "").replace("&", " and ")
    s = re.sub(r"\s*\([^)]{0,24}\)\s*$", "", s)
    s = re.sub(r"\b(?:the|a|an)\b", " ", s)
    s = s.replace("colour", "color").replace("centre", "center")
    return " ".join(re.sub(r"[^a-z0-9+#%'/. -]+", " ", s).split()).strip(" .-")


def names_for(thing: str, app: str) -> list[tuple[str, str]]:
    """The names that would be `thing`, best first, each with the noun that was taken off ("button")."""
    said = norm(thing)
    forms: list[tuple[str, str]] = []

    def add(name, noun=""):
        if name and all(name != f for f, _ in forms):
            forms.append((name, noun))

    table = ALIASES.get(app, {})
    stripped, noun = said, ""
    if m := _TRAILING_NOUN.search(said):
        stripped, noun = said[: m.start()], m[0].strip().rstrip("s")
    for key in (said, stripped):
        for alias in (*table.get(key, ()), *COMMON.get(key, ())):
            add(norm(alias), noun)
    add(said)
    add(stripped, noun)
    # "new folder" is often the button that says Add Folder, "the sidebar button" the one that says Toggle Sidebar
    if stripped.startswith("new "):
        add("add " + stripped[4:], noun)
    if noun in ("button", "switch") and stripped == "sidebar":
        for verb in ("show", "hide", "toggle"):
            add(f"{verb} sidebar", noun)
    for base in (stripped,):
        short = _WHAT_IT_DOES.sub("", base)
        if short != base:
            for alias in table.get(short, ()):
                add(norm(alias), noun)
            add(short, noun)
    if stripped.endswith("s") and len(stripped) > 4:
        add(stripped[:-1], noun)
    elif stripped and len(stripped) > 3:
        add(stripped + "s", noun)
    return forms


def _names_of(el: dict) -> list[str]:
    out = []
    for key in ("title", "label", "help", "value"):
        v = el.get(key)
        if not v or key == "value" and el.get("role") not in ("AXStaticText", "AXRadioButton", "AXPopUpButton", "AXMenuButton"):
            continue
        text = norm(str(v).split("\n")[0])
        if text and text not in out:
            out.append(text)
    return out


def _rect(el: dict) -> Rect:
    return el["x"], el["y"], el["w"], el["h"]


def _same_place(a: Rect, b: Rect) -> bool:
    cx, cy = a[0] + a[2] / 2, a[1] + a[3] / 2
    dx, dy = b[0] + b[2] / 2, b[1] + b[3] / 2
    return abs(cx - dx) <= max(a[2], b[2]) / 2 + 4 and abs(cy - dy) <= max(a[3], b[3]) / 2 + 4


def _distinct(spots: list[Spot]) -> list[Spot]:
    out: list[Spot] = []
    for s in spots:
        if not any(_same_place(s.rect, o.rect) for o in out):
            out.append(s)
    return out


def _sized(el: dict, look: Look) -> bool:
    """Small enough to be one control, not a whole pane."""
    w = look.window()
    return el["w"] >= 4 and el["h"] >= 4 and (not w[2] or el["w"] * el["h"] <= 0.2 * w[2] * w[3])


def _shows(look: Look, rect: Rect, name: str) -> bool:
    x, y, w, h = rect
    return any(
        x - 4 <= p["rect"][0] + p["rect"][2] / 2 <= x + w + 4 and y - 4 <= p["rect"][1] + p["rect"][3] / 2 <= y + h + 4 and (name in p["text"] or alike(p["text"], name))
        for p in phrases(look.words)
    )


def controls(look: Look, forms: list[tuple[str, str]], roles: set[str] | None = None) -> Found:
    """Controls of the windows by one of the names; pressable things before texts and rows."""
    hidden = False
    for name, noun in forms:
        wanted = roles or ROLE_NOUNS.get(noun)
        groups: list[list[Spot]] = [[], [], []]
        for el in look.elements:
            own = _names_of(el)
            if not own:
                continue
            role = el.get("role", "")
            if name in own:
                rank = 0 if role in PRESSABLE and (not wanted or role in wanted) else 1 if role in PRESSABLE else 2 if role in ROWS else None
            elif role in PRESSABLE and noun and any(o == f"{name} {noun}" for o in own):
                rank = 0
            else:
                rank = None
            if rank is None or not _sized(el, look):
                continue
            if el.get("over"):
                hidden = True
                continue
            # Some apps name texts that are scrolled out of sight: where the window was read, it has to show there.
            if rank == 2 and role == "AXStaticText" and look.words and not _shows(look, _rect(el), name):
                continue
            groups[rank].append(Spot(_rect(el), str(el.get("title") or el.get("label") or el.get("value") or el.get("help") or name), "control", disabled=el.get("enabled") is False))
        for rank, group in enumerate(groups):
            found = _distinct(group)
            if not found:
                continue
            if wanted and rank == 1 and noun in ("tab", "menu", "slider", "checkbox"):
                continue  # "the Insert tab" is not the Insert key of some other thing, "the zoom slider" no zoom menu
            return Found(found[:4])
    return Found([], hidden)


def menu_items(look: Look, forms: list[tuple[str, str]], path: list[str] | None = None) -> Found:
    """Items of the menu bar by name, or by a path said as "Edit > Preferences". The place is the title in the bar."""
    spots: list[Spot] = []
    if path:
        want = [norm(p) for p in path]
        for el in look.menus:
            parts = [norm(p) for p in str(el.get("group") or "").split(" > ")]
            if parts == want or len(parts) >= len(want) > 1 and parts[0] == want[0] and parts[-1] == want[-1]:
                spots.append(Spot(_rect(el), str(el.get("title") or ""), "menu", str(el.get("group")), str(el.get("help") or ""), el.get("enabled") is False))
        return Found(spots[:1])
    for name, noun in forms:
        for el in look.menus:
            title, parts = norm(el.get("title")), str(el.get("group") or "").split(" > ")
            bar = len(parts) == 1
            if title != name or noun == "menu" and not bar or noun in ("button", "tab", "field", "box", "slider", "checkbox"):
                continue
            spots.append(Spot(_rect(el), str(el.get("title") or ""), "menu", str(el.get("group")), str(el.get("help") or ""), el.get("enabled") is False))
        if spots:
            # the title in the bar first, then the shortest way there
            spots.sort(key=lambda s: (s.path.count(" > "), s.disabled))
            same = [s for s in spots if s.path.count(" > ") == spots[0].path.count(" > ") and s.disabled == spots[0].disabled]
            return Found(same[:3])
    return Found([])


# What text recognition takes for what, in small letters: one of these in a word of five letters or more is forgiven.
_ALIKE = ({"y", "v"}, {"g", "a"}, {"g", "o"}, {"g", "q"}, {"l", "i"}, {"l", "1"}, {"i", "1"}, {"o", "0"}, {"c", "e"}, {"n", "h"})


def alike(read: str, name: str) -> bool:
    if read == name:
        return True
    if len(name) < 5 or len(read) != len(name):
        return False
    off = [(a, b) for a, b in zip(read, name) if a != b]
    return len(off) == 1 and any({*off[0]} == pair for pair in _ALIKE)


def phrases(words: list[dict]) -> list[dict]:
    """Every run of words of one line that stand close together: what a label on screen can say."""
    lines: dict[int, list[dict]] = {}
    for w in words:
        if str(w.get("value") or "").strip() and not w.get("over"):
            lines.setdefault(w.get("n", 0), []).append(w)
    out = []
    for line in lines.values():
        line.sort(key=lambda w: w["x"])
        for i in range(len(line)):
            x0, y0, x1, y1 = line[i]["x"], line[i]["y"], line[i]["x"] + line[i]["w"], line[i]["y"] + line[i]["h"]
            said = []
            for j in range(i, min(i + 6, len(line))):
                w = line[j]
                if j > i and w["x"] - x1 > 0.9 * max(y1 - y0, w["h"]):
                    break
                said.append(w["value"])
                x1, y0, y1 = max(x1, w["x"] + w["w"]), min(y0, w["y"]), max(y1, w["y"] + w["h"])
                alone = (i == 0 or line[i]["x"] - (line[i - 1]["x"] + line[i - 1]["w"]) > 0.9 * line[i]["h"]) and (j == len(line) - 1 or line[j + 1]["x"] - x1 > 0.9 * line[i]["h"])
                out.append({"text": norm(" ".join(said)), "rect": (x0, y0, x1 - x0, y1 - y0), "shown": " ".join(said), "alone": alone})
    return out


def written(look: Look, forms: list[tuple[str, str]], app: str) -> Found:
    """A label that the window shows. A word that stands by itself counts before one inside a longer line."""
    all_ = phrases(look.words)
    for name, _ in forms:
        if len(name) < 3 and name != "UV".lower():
            continue
        hits = [p for p in all_ if alike(p["text"], name)]
        if not hits:
            continue
        alone = [p for p in hits if p["alone"]] or ([p for p in hits if " " in name] if " " in name else [])
        if not alone:
            # inside a row of titles ("View Select Add Object"): the header of an app that draws itself
            alone = [p for p in hits if app in DRAWN and _in_a_header(p["rect"], look)]
        spots = _distinct([Spot(p["rect"], p["shown"].strip(" *•·|") or p["shown"], "words") for p in alone])
        if spots:
            return Found(spots[:4])
    return Found([])


def _in_a_header(rect: Rect, look: Look) -> bool:
    w = look.window()
    return bool(w[3]) and (rect[1] - w[1] < 0.12 * w[3] or w[1] + w[3] - rect[1] - rect[3] < 0.08 * w[3])


def resolve_pages(look: Look) -> list[Spot]:
    """The page buttons at the bottom of Resolve in their order from the left: controls, or their names where
    Accessibility does not give them."""
    w = look.window()
    if not w[3]:
        return []
    low = [(el.get("title") or "", _rect(el)) for el in look.elements if el.get("role") in PRESSABLE and el["y"] > w[1] + w[3] - 60 and not el.get("over")]
    low = [(name, rect) for name, rect in low if norm(name) in RESOLVE_PAGES]
    if len(low) < 4:
        low = []
        for p in phrases(look.words):
            if p["rect"][1] > w[1] + w[3] - 60 and (page := next((n for n in RESOLVE_PAGES if alike(p["text"], n)), None)):
                x, y, wide, high = p["rect"]
                low.append((page.title(), (x - 8, y - 22, wide + 16, high + 24)))
    low.sort(key=lambda p: p[1][0])
    # one word at the bottom is not the bar
    return [Spot(rect, name, "place", nth=i + 1, of="button at the bottom") for i, (name, rect) in enumerate(low)] if len(low) >= 4 else []


def known_place(look: Look, forms: list[tuple[str, str]], app: str) -> Found:
    """Where this app always has it: Resolve's page buttons, Blender's workspace tabs and the icons of its bars."""
    if app == "DaVinci Resolve" and any(noun in ("page", "workspace") for _, noun in forms):
        pages = resolve_pages(look)
        for name, _ in forms:
            if hit := next((s for s in pages if norm(s.name) == name), None):
                return Found([hit])
    if app == "Blender":
        w = look.window()
        header = [p for p in phrases(look.words) if w[3] and p["rect"][1] - w[1] < 70]
        for name, noun in forms:
            if name in BLENDER_WORKSPACES and noun in ("", "tab", "workspace", "page"):
                if hits := [p for p in header if alike(p["text"], name)]:
                    x, y, wide, high = hits[0]["rect"]
                    return Found([Spot((x, y, wide, high), hits[0]["shown"], "place", nth=0, of="workspace tab at the top")])
        for name, noun in forms:
            if noun not in ("workspace", "menu") and (spot := point_icons.blender(look, name, noun)):
                return Found([Spot(spot[0], spot[1], "place", of=spot[2])])
    return Found([])


def _search_fields(look: Look) -> list[Spot]:
    """The fields that are for searching: a search field (often without a name), or a text field named for it."""
    return _distinct([Spot(_rect(e), "Search", "control") for e in look.elements if not e.get("over") and (
        e.get("role") == "AXSearchField" or e.get("role") in ("AXTextField", "AXComboBox") and any(n.startswith("search") for n in _names_of(e)))])


def locate(thing: str, app: str, look: Look) -> Found:
    """Where `thing` is in `look`, or nothing."""
    if ">" in thing:
        path = [p.strip() for p in thing.split(">") if p.strip()]
        return menu_items(look, [], path) or controls(look, names_for(path[-1], app))
    forms = names_for(thing, app)
    noun = next((n for _, n in forms if n), "")
    if app in DRAWN and (place := known_place(look, forms, app)):
        return place
    # "the search box" is the field to type in, also where a button beside it is what is called Search
    searching = noun in ("field", "box", "bar") and any(name == "search" for name, _ in forms)
    if searching and len(fields := _search_fields(look)) == 1:
        return Found(fields)
    # a control by the name is what is meant before a line of a menu, and a menu before a word on the screen
    if found := controls(look, forms):
        return found
    if noun not in ("button", "tab", "field", "box", "slider", "checkbox") and app != "Blender" and (items := menu_items(look, forms)):
        return items
    if app in DRAWN or len(look.elements) < 12:
        if words := written(look, forms, app):
            return words
        if app == "Blender" and (items := menu_items(look, forms)):
            return items
    return Found([], found.covered)


def whereabouts(spot: Spot, look: Look) -> str:
    """ "at the bottom", "at the top right": in the window it is in."""
    x, y = spot.rect[0] + spot.rect[2] / 2, spot.rect[1] + spot.rect[3] / 2
    holding = [w for w in look.windows if w[0] <= x <= w[0] + w[2] and w[1] <= y <= w[1] + w[3]]
    w = max(holding, key=lambda w: w[2] * w[3]) if holding else look.window()
    if not w[2] or not w[3]:
        return ""
    fx, fy = (x - w[0]) / w[2], (y - w[1]) / w[3]
    down = "at the top" if fy < 0.17 else "at the bottom" if fy > 0.85 else "in the middle"
    side = " left" if fx < 0.22 else " right" if fx > 0.78 else ""
    if down == "in the middle" and side:
        return f"on the{side}"
    return down + side


_ORDINALS = ("", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth")


def sentence(found: Found, look: Look, thing: str) -> str:
    """One sentence about what is marked."""
    spot = found.spots[0]
    name = re.sub(r"\s*(?:…|\.\.\.)$", "", spot.name).strip() or thing
    grey = " It is greyed out right now." if spot.disabled else ""
    if len(found.spots) > 1:
        many = "two" if len(found.spots) == 2 else "three" if len(found.spots) == 3 else str(len(found.spots))
        return f"There are {many} things called {name} here; I marked each of them.{grey}"
    if spot.source == "menu":
        path = spot.path.replace("…", "")
        keys = f", or press {spot.keys}" if spot.keys else ""
        if " > " not in path:
            return f"{name} is in the menu bar at the top."
        top = path.split(" > ")[0]
        first = f"It is in the {top} menu: {path}{keys}."
        return (first if look.front else f"Click the {look.app} window first. {first}") + grey
    if spot.nth and spot.of:
        return f"The {name} {'page' if 'bottom' in spot.of else 'tab'} is the {_ORDINALS[spot.nth]} {spot.of}."
    if spot.of:
        return f"{name} is the {spot.of}."
    where = whereabouts(spot, look)
    noun = "" if _TRAILING_NOUN.search(norm(name)) else (m[0] if (m := _TRAILING_NOUN.search(norm(thing))) else "")
    if where:
        return f"{name}{noun} is {where}, where I marked it.{grey}"
    return f"I marked {name}{noun}.{grey}"


def label(spot: Spot) -> str:
    """What the mark says."""
    # A ring around a word needs no tag that says the word again, and a tag would hide the next rows of a menu.
    if spot.source == "words" and not spot.of:
        return ""
    if spot.source == "menu" and " > " in spot.path:
        text = spot.path.replace("…", "")
    else:
        text = re.sub(r"\s*(?:…|\.\.\.)$", "", spot.name)
    return text if len(text) <= 48 else text[:47] + "…"


def elsewhere(thing: str, app: str, look: Look) -> tuple[Found, str] | None:
    """(the way there, what to say) for a thing that is on another page or tab of the app; None when that is not known,
    or the app is already on that page."""
    for pattern, place, kind in LIVES.get(app, ()):
        if not re.search(pattern, thing.casefold()):
            continue
        what = thing if re.match(r"(?:the|a|an) ", thing) else f"the {thing}"
        way = locate(f"{place} {kind}", app, look)
        if not way:
            return Found([]), f"I don't see {what} here. It is on the {place} {kind}."
        spot = way.spots[0]
        if any(el.get("title") == spot.name and (el.get("selected") or el.get("value") == "1") and _same_place(_rect(el), spot.rect) for el in look.elements):
            return None
        where = " at the bottom" if app == "DaVinci Resolve" else " at the top"
        spot = replace(spot, name=place)  # not as text recognition misread it ("Sculptina")
        return Found([spot]), f"{what[0].upper()}{what[1:]} is on the {place} {kind}. I marked the way there{where}."
    return None


def not_found(thing: str, app: str, look: Look) -> str:
    """Said when it is not there, with the way to it where that is known."""
    what = thing if re.match(r"(?:the|a|an) ", thing) else f"the {thing}"
    if not look.app:
        # "the Bevel button"; a request worded as a deed ("add a bevel modifier") is no name of a thing
        if re.match(r"(?:add|make|create|change|turn|open|go|get|export|import|render|save|insert|delete|remove|enable|disable|set|switch)\b", thing):
            return f"{app or 'That app'} is not open, so I can't show you where that is."
        if m := _TRAILING_NOUN.search(thing):
            what = f"the {thing[: m.start()][:1].upper()}{thing[1 : m.start()]}{m[0]}"
        return f"{app or 'That app'} is not open, so I can't point at {what}."
    if look.warming:
        return f"I can't find {what} yet: I am still getting ready to read the words in {look.app}, which happens once after an update. Ask again in half a minute."
    hints = {
        "DaVinci Resolve": "Some buttons only show on their own page, or with a clip open.",
        "Blender": "It may be in another editor, mode or workspace, or in a closed panel.",
        "Microsoft Word": "It may be on another tab of the ribbon.",
        "Microsoft Excel": "It may be on another tab of the ribbon.",
        "Microsoft PowerPoint": "It may be on another tab of the ribbon.",
    }
    hint = hints.get(app) or "It may be scrolled out of view or in a closed panel."
    return f"I don't see {what} in {look.app} right now. {hint}"
