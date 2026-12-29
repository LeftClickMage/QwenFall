"""What Tantis is doing right now, in plain words, for the bubble at the top right ("Opening YouTube").

The owner, 26 December: the three dots of Autopilot say what it works on when the pointer is on them. The words go out as
`detail` of computer.label.updated. What is typed is never in them: it can be a password.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import parse_qs, unquote, urlsplit

from .commands import command_element, element_name
from .fronting import OPENS, site_name
from .websites import _SITES, ENGINES, engine_of, engine_words, searched_in

LONGEST = 48
BEGIN = "Working out what to do"
SKIPPING = "Skipping in the video"
NOTE = "Writing the note"

_WRITTEN = {
    "youtube": "YouTube", "youtube music": "YouTube Music", "youtube studio": "YouTube Studio", "chatgpt": "ChatGPT", "tiktok": "TikTok",
    "linkedin": "LinkedIn", "hbo max": "HBO Max", "soundcloud": "SoundCloud", "github": "GitHub", "ebay": "eBay", "imdb": "IMDb", "cnn": "CNN",
    "bbc": "BBC", "espn": "ESPN", "paypal": "PayPal", "stackoverflow": "Stack Overflow", "stack overflow": "Stack Overflow",
}  # fmt: skip
_FIRST_NAME: dict[str, str] = {}  # address -> the first name on the list
for _name, _host in _SITES.items():
    _FIRST_NAME.setdefault(_host.removeprefix("www."), _name)


def short(words: str) -> str:
    """One line of at most LONGEST characters, cut after a whole word; a quotation that is cut is closed again."""
    said = " ".join(words.split()).rstrip(".")
    if len(said) <= LONGEST:
        return said
    said = re.sub(r"\s+\S*$", "", said[: LONGEST - 1]) if " " in said[: LONGEST - 1] else said[: LONGEST - 2]
    return said.rstrip(" ,.;:-\u2013\u2014\u201c") + "\u2026" + ("\u201d" if said.count("\u201c") > said.count("\u201d") else "")


def place(address: str) -> str:
    """ "YouTube" for its address, else the host: "nytimes.com"."""
    parts = urlsplit(address if "://" in address else "https://" + address)
    host = re.sub(r"^(?:www|m)\.", "", (parts.hostname or "").lower())
    if not host:
        return ""
    first = parts.path.strip("/").split("/")[0]
    name = _FIRST_NAME.get(f"{host}/{first}") or _FIRST_NAME.get(host)
    if name is None and site_name("https://" + host) in _SITES:
        name = site_name("https://" + host)
    return host if name is None or "." in name else _WRITTEN.get(name) or " ".join(w[:1].upper() + w[1:] for w in name.split())


def _to_open(text: str) -> str:
    text = " ".join(text.split())
    if text.lower().startswith(OPENS):
        return short(f"Switching to {text[len(OPENS) :]}")
    if re.match(r"(?:https?://|www\.)|[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|edu|gov|io|tv|ai|dev|app)(?:/|$)", text, re.I):
        there = place(text)
        parts = urlsplit(text)
        if re.search(r"(?:^|\.)google\.", parts.hostname or "") and (words := parse_qs(parts.query).get("q")):
            return short(f"Searching Google for {words[0]}")
        if words := engine_words(text):
            return short(f"Searching {ENGINES[engine_of(text)][0]} for {words}")
        if words := searched_in(text):
            return short(f"Searching {there} for {words}")
        return short(f"Opening {there}") if there else "Opening a page"
    if text.startswith(("/", "~", "file:")):
        return short(f"Opening {PurePosixPath(unquote(text)).name or 'a folder'}")
    return short(f"Opening {text}") if text else ""


_KEYS = {
    "cmd+t": "Opening a new tab", "cmd+shift+t": "Reopening the last tab", "cmd+w": "Closing the tab", "cmd+l": "Going to the address bar",
    "cmd+r": "Reloading the page", "cmd+f": "Searching the page", "cmd+c": "Copying", "cmd+x": "Cutting", "cmd+v": "Pasting", "cmd+z": "Undoing",
    "cmd+shift+z": "Redoing", "cmd+a": "Selecting everything", "cmd+s": "Saving", "cmd+p": "Opening the print window", "cmd+tab": "Switching apps",
    "cmd+space": "Opening Spotlight", "cmd+y": "Opening the history", "cmd+shift+h": "Opening the history", "cmd+alt+r": "Switching reader view", "cmd+shift+r": "Switching reader view",
    "cmd+shift+3": "Taking a screenshot", "cmd+shift+4": "Choosing what to capture", "cmd+ctrl+q": "Locking the screen", "cmd+[": "Going back", "cmd+]": "Going forward", "cmd+left": "Going back", "cmd+right": "Going forward",
    "ctrl+tab": "Switching tabs", "ctrl+shift+tab": "Switching tabs", "cmd+up": "Going to the top", "cmd+down": "Going to the bottom",
    "pageup": "Scrolling", "pagedown": "Scrolling", "home": "Going to the top", "end": "Going to the bottom", "cmd+=": "Zooming in", "cmd+-": "Zooming out",
}  # fmt: skip
_NEW = {"notes": "note", "microsoft word": "document", "pages": "document", "textedit": "document", "mail": "message", "messages": "message", "finder": "window"}


def _pressed(keys, app: str) -> str:
    keys = [{"command": "cmd", "control": "ctrl", "option": "alt"}.get(str(k).lower(), str(k).lower()) for k in keys or ()]
    held = [k for k in ("cmd", "ctrl", "alt", "shift") if k in keys]
    named = "+".join([*held, *(k for k in keys if k not in held)])
    if named == "cmd+n":
        return f"Making a new {_NEW.get(app.lower(), 'window')}"
    if re.fullmatch(r"cmd\+[1-9]", named):
        return "Switching tabs"
    return _KEYS.get(named, "Pressing a key")


def for_command(cmd, app: str | None = None) -> str:
    """What one line does; "" for a line that is nothing to tell of (a wait, a look). `app`: the one in front."""
    verb, args, app = cmd.verb, cmd.args, (app or "").strip()
    element = command_element(cmd)
    name = " ".join((element_name(element) if element else str(args.get("name") or "")).replace("\u201c", "").replace("\u201d", "").split())
    if verb == "open":
        return _to_open(str(args.get("text") or ""))
    if verb == "quit":
        return short(f"Quitting {args.get('text')}")
    if verb in ("click", "double", "el_press"):
        return short(f"Clicking \u201c{name}\u201d") if name else "Clicking"
    if verb == "el_type" and name:
        return short(f"Typing into \u201c{name}\u201d")
    if verb in ("type", "el_type"):
        return short(f"Typing into {app}") if app else "Typing"
    if verb == "press":
        return _pressed(args.get("keys"), app)
    return {"scroll": "Scrolling", "drag": "Dragging", "copy": "Copying a picture"}.get(verb, "")


_VIDEO = {
    "pause": "Pausing the video", "resume": "Playing the video", "mute": "Muting the video", "unmute": "Turning the sound on", "fullscreen": "Filling the screen with the video",
    "fullscreen_off": "Leaving full screen", "captions_on": "Turning captions on", "captions_off": "Turning captions off", "captions": "Switching the captions",
    "theater": "Turning theater mode on", "theater_off": "Turning theater mode off", "next": "Going to the next video", "restart": "Starting the video again",
    "faster": "Speeding the video up", "slower": "Slowing the video down", "skip_ad": "Skipping the ad",
    "like": "Liking the video", "dislike": "Disliking the video", "unlike": "Taking the like back", "undislike": "Taking the dislike back",
    "subscribe": "Subscribing",
    "chapter_next": "Going to the next chapter", "chapter_previous": "Going back a chapter", "miniplayer": "Opening the mini player",
    "miniplayer_off": "Leaving the mini player", "autoplay_on": "Turning autoplay on", "autoplay_off": "Turning autoplay off",
}  # fmt: skip
_INSTANT = {
    "volume": "Changing the volume", "place": "Moving the window", "close": "Closing the window", "pass": "Opening the page in another browser",
    "float": "Putting the video in a small window", "front": "Bringing the window forward", "tab": "Opening the tab", "playing": "Opening the tab that plays", "type": "Typing",
    "scroll": "Scrolling", "repeat": "Scrolling", "click": "Clicking",
}  # fmt: skip


def for_intent(intent, app: str | None = None) -> str:
    """The same for an instant command (instant.py), which is one thing to the user, however many keys it takes."""
    if intent.kind == "open":
        return _to_open(intent.text)
    if intent.kind == "quit":
        return short(f"Quitting {intent.text}")
    if intent.kind == "press":
        return _pressed(intent.keys, app or "")
    if intent.kind == "new":
        return _pressed(("cmd", "n"), intent.text) if "n" in intent.keys else "Opening a new tab"
    if intent.kind == "video":
        return _VIDEO.get(intent.text) or ("Changing the speed" if intent.text.startswith("speed") else "Working on the video")
    return _INSTANT.get(intent.kind, "")


_FILES = {
    "show": "Looking for it in Finder", "select": "Looking for it in Finder", "move": "Moving files", "copy": "Copying files", "create": "Making a folder",
    "rename": "Renaming files", "up": "Going up a folder", "undo": "Putting it back", "trash": "Moving files to the Trash",
}  # fmt: skip


def for_files(step) -> str:
    return _FILES.get(step.do, "")
