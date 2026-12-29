"""Finding, showing and moving files and folders: "move the essay from Downloads to my Homework folder".

A small model that drags icons in Finder drops them in the wrong place, so the
request is read here and the files are moved by the Mac itself. Finder then
shows the result.

  file_request(text, app)   the steps that all of `text` asks for, or None (the model reads it)
  card_request(text)        the same for an SD card or USB drive: shown, or copied from (cards.py)
  Files(...)                looks up what a step names, and carries it out

What it never does: replace anything, delete for good (a delete goes to the
Trash, once, and "put it back" undoes it), leave the home folder, touch
hidden files, ~/Library or what is inside an app, or run because a model or a
web page says so (Session.start passes only the user's own words). A name that
fits several files moves none of them. Every move can be undone.
"""

from __future__ import annotations

import ctypes
import errno
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import unicodedata
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from . import at_once, cards, naming
from .about_page import page_about
from .floating import asked as floats_a_video
from .here import known_name, site_here
from .instant import _PLEASE_SUFFIX, _POLITE, is_browser, to_place
from .passing import asked as passes_a_page
from .wordings import asks_for_downloads

HOME: Path | None = None  # tests put a folder of their own here
SEARCH_DEPTH = 5
SEARCH_ENTRIES = 40_000
SEARCH_S = 5.0
UNDO_S = 900.0
MAX_ITEMS = 2000
LISTED = 14  # lines of a folder that are told


class FilesError(Exception):
    """Nothing was moved by the step; the message is for the user."""


class NoFolder(FilesError):
    """No folder has the name that was said."""


class Declined(FilesError):
    """The user said no."""


# ---------------------------------------------------------------- what is said

_PLACES = {
    "desktop": "Desktop", "documents": "Documents", "document": "Documents", "downloads": "Downloads", "download": "Downloads",
    "pictures": "Pictures", "movies": "Movies", "music": "Music", "public": "Public", "home": "", "icloud": "icloud", "icloud drive": "icloud",
}  # fmt: skip
_SURE_PLACES = {"desktop", "documents", "downloads", "icloud drive"}  # "go to Music" may be the app
_KINDS: dict[str, tuple[str, ...]] = {
    "pdf": ("pdf",),
    "picture": ("png", "jpg", "jpeg", "heic", "heif", "hif", "gif", "webp", "tif", "tiff", "bmp", *cards.RAWS),
    "raw photo": cards.RAWS,
    "screenshot": ("png", "jpg", "jpeg", "heic", "tiff"),
    "video": ("mp4", "mov", "m4v", "mkv", "avi", "webm", "mxf", "mts", "m2ts", "braw", "r3d", "nev", "crm", "insv"),
    "recording": ("mp4", "mov", "m4a", "wav", "mp3"),
    "song": ("mp3", "m4a", "wav", "aac", "flac", "aiff"),
    "word document": ("docx", "doc"),
    "document": ("pdf", "docx", "doc", "pages", "rtf", "txt", "md", "odt"),
    "spreadsheet": ("xlsx", "xls", "csv", "numbers"),
    "presentation": ("pptx", "ppt", "key"),
    "zip": ("zip", "7z", "rar", "tar", "gz"),
    "text file": ("txt", "md", "rtf"),
    "file": (), "download": (), "folder": (), "item": (),
}  # fmt: skip
_SAME_KIND = (
    {"jpg", "jpeg"},
    {"tif", "tiff"},
    {"doc", "docx"},
    {"xls", "xlsx"},
    {"ppt", "pptx"},
    {"heic", "heif", "hif"},
)
_KIND_WORDS = {
    "pdf": "pdf", "pdf file": "pdf", "picture": "picture", "photo": "picture", "image": "picture", "pic": "picture",
    "screenshot": "screenshot", "screen shot": "screenshot", "video": "video", "movie": "video", "video file": "video", "clip": "video", "video clip": "video",
    "recording": "recording", "screen recording": "recording", "song": "song", "audio file": "song", "word document": "word document",
    "word file": "word document", "word doc": "word document", "document": "document", "doc": "document", "spreadsheet": "spreadsheet",
    "excel file": "spreadsheet", "presentation": "presentation", "powerpoint": "presentation", "slideshow": "presentation",
    "zip": "zip", "zip file": "zip", "text file": "text file", "file": "file", "download": "download", "folder": "folder", "item": "item",
    "thing": "item", "raw photo": "raw photo", "raw picture": "raw photo", "raw image": "raw photo",
}  # fmt: skip
_EXTENSIONS = sorted(
    {e for k in _KINDS.values() for e in k} | {"html", "json", "py", "c", "java", "swift", "dmg", "svg", "psd"},
    key=len,
    reverse=True,
)
_OF_IT = r"(?:file|photo|picture|image|video|clip)"  # "JPEG photos", "MP4 clips"
_KIND = rf"(?:\.?(?:{'|'.join(_EXTENSIONS)}) {_OF_IT}s?|{'|'.join(re.escape(k) for k in sorted(_KIND_WORDS, key=len, reverse=True))})"
_KINDS_MANY = rf"(?:\.?(?:{'|'.join(_EXTENSIONS)})(?: {_OF_IT}s|s)|(?:{'|'.join(re.escape(k) for k in sorted(_KIND_WORDS, key=len, reverse=True))})s)"
_FILE_WORD = re.compile(rf"\b(?:{_KIND}|{_KINDS_MANY}|directory|\w+\.(?:{'|'.join(_EXTENSIONS)}))\b", re.I)
_FOLDER = r"(?:sub[- ]?)?(?:folder|directory)"
# Things other than files that people move, and places that are not folders on this Mac.
_NOT_A_FILE = re.compile(
    r"\b(?:windows?|mouse|pointer|cursor|tabs?|e-?mails?|messages?|meetings?|events?|appointments?|reminders?|slides?|rows?|columns?|cells?|lines?"
    r"|paragraphs?|sentences?|cards?|tasks?|bookmarks?|widgets?|icons?|dock|chats?|conversations?|notes?|playlists?|contacts?|layers?|shapes?|text|words?)\b",
    re.I,
)
_ELSEWHERE = re.compile(
    r"\b(?:in|on|to|into|onto|from|of)\s+(?:the\s+|my\s+|an?\s+)?(?:e-?mail|mail|gmail|inbox|outlook|google drive|google docs|onedrive|dropbox|github|web ?site|internet"
    r"|web|browser|youtube|instagram|reddit|amazon|google|notes?(?: app)?|photos(?: app)?|bookmarks?|playlist|teams|slack|discord|canvas|messages|chat"
    r"|trash(?: can)?|bin|recycle bin|usb(?: drive| stick)?|external drive|server|chrome|safari|orion|zen|vs ?code|xcode|terminal)\b(?!\s+folder)"
    r"|\b(?:delete|trash|remove|throw away|get rid of|erase|empty|e-?mail|attach|upload|print|compress|unzip|open with)\b",
    re.I,
)
_HERE = re.compile(rf"(?:here|this {_FOLDER}|the (?:current|open|same) {_FOLDER}|this (?:window|place))", re.I)
_THERE = re.compile(rf"(?:there|it|that(?: new)? {_FOLDER}|the new {_FOLDER}|inside|that)", re.I)
_SELECTED = re.compile(
    rf"(?:(?:this|that|these|those)(?: (?:{_KIND}|{_KINDS_MANY}))?|(?:the |my |all (?:the |my )?)?(?:selected|highlighted)(?: (?:{_KIND}|{_KINDS_MANY}|ones?))?|(?:the |my )?selection"
    rf"|(?:the |this )?highlighter (?:{_KIND}|{_KINDS_MANY})"  # heard for "highlighted"
    rf"|(?:what|whatever|everything) (?:i(?:'ve| have)? |is )(?:selected|highlighted)"
    rf"|(?:the )?currently (?:selected|highlighted)(?: (?:{_KIND}|{_KINDS_MANY}))?"
    rf"|(?:the |that )?(?:{_KIND}|{_KINDS_MANY}|ones?) (?:that )?(?:(?:i(?:'ve| have)?|i just|is|are|'s)(?: currently)? |that's (?:currently )?)(?:selected|highlighted))",
    re.I,
)
_THAT_FOLDER = re.compile(rf"(?:that|this|the)(?: (?:new|same|whole|entire))* {_FOLDER}", re.I)  # in a later step
_IN = r"(?:in(?:side)?(?: of)?|on|from|out of|off(?: of)?|under|within)"
_INTO = r"(?:to|into|onto|inside(?: of)?|in|on|under|over to)"
_CALLED = r"(?:called|named|titled|with the name|by the name of)"


@dataclass(frozen=True)
class Place:
    """A folder as it was said. `known` is a place under the home folder."""

    name: str = ""
    known: str | None = None
    here: bool = False  # the folder that Finder shows
    there: bool = False  # the one the step before was about
    it: bool = False  # ... "in it", not "there": a folder that was moved is meant itself
    new: bool = False
    maybe: bool = False  # "a folder called Old Stuff": made when there is none
    inside: Place | None = None
    disk: str = ""  # an SD card or USB drive, in the words that were said


@dataclass(frozen=True)
class What:
    """Files or folders as they were said."""

    name: str = ""
    kind: str = ""  # a key of _KINDS, or ".ext"
    every: bool = False
    newest: int = 0
    selected: bool = False
    before: bool = False  # "it": what the step before was about
    day: str = ""  # of one shoot: "today", "yesterday", "last", "thursday", "12-17"
    container: bool = False  # "that folder": the one the step before made, or moved into
    source: Place | None = None
    said: str = ""  # all the words, when they can be a folder's name too: "test video files"
    count: int = 0  # "the three lab reports": as many as fit the name


@dataclass(frozen=True)
class Step:
    do: str  # show | select | move | copy | create | rename | up | undo | trash | refuse
    what: What | None = None
    to: Place | None = None
    name: str = ""
    opens: bool = False  # show: a document is opened, not only shown
    paths: tuple[tuple[str, ...], ...] = ()  # create: a whole tree, each path from `to` down (folders.py)
    blank: tuple[tuple[str, ...], ...] = ()  # ... those of them that are empty files
    at: tuple[str, ...] = ()  # ... and the one that "it" is afterwards
    other: Step | None = None  # what it means when there is no such folder: "inside of most recent shoot"
    added: naming.Added | None = None  # rename: words that are added to the old names, of one file or many
    names: tuple[str, ...] = ()  # rename several: a new name for each, or one that is counted up


def _strip(words: str) -> str:
    return re.sub(r"^(?:(?:the|my|our|a|an)\s+)+", "", words.strip(" ,.!?\"'\u201c\u201d"), flags=re.I).strip()


@lru_cache(512)
def _place(words: str, sure: bool = False) -> Place | None:
    """The folder `words` name; `sure` only when they clearly say a folder."""
    words = words.strip(" ,.!?")
    if len(path := re.split(r"\s*(?:/|-*>|\u2192|\bslash\b)\s*", words)) > 1 and all(path):  # "media/To Run Free/media"
        place = None
        for part in path:
            if (
                (inner := _place(part)) is None
                or inner.there
                or inner.here
                or inner.new
                or inner.known is not None
                and place
            ):
                return None
            place = replace(inner, inside=place) if place else inner
        return place
    # "The media folder of To Run Free"
    if (
        m := re.fullmatch(rf"(?P<a>(?:the |my )?(?:[\w']+ )?{_FOLDER}) (?:for|of|belonging to) (?P<b>.+)", words, re.I)
    ) and not re.search(_CALLED, words, re.I):
        inner, outer = _place(m["a"], True), _place(m["b"])
        if inner and outer and inner.name and not (outer.there or outer.here or outer.new):
            return replace(inner, inside=outer)
    if _HERE.fullmatch(words):
        return Place(here=True)
    if _THERE.fullmatch(words):
        return Place(there=True, it=re.fullmatch("there", words, re.I) is None)
    if re.fullmatch(
        rf"(?:an?|one|another|(?:its|their) own|the same)(?: (?:new|single|separate|different|brand new))* {_FOLDER}(?: of (?:its|their) own)?",
        words,
        re.I,
    ):
        return Place(new=True)  # named after what goes into it
    if re.fullmatch(_FOLDER, _strip(words), re.I):
        return None  # "the folder": which one?
    if re.fullmatch(r"(?:the |my )?media", words, re.I):
        return Place(name="media")  # said like Downloads is
    new = re.match(
        rf"(?:(?:an?|the|another|one)?\s*(?:brand )?new|another|(?:an?|one) (?:separate|different)) {_FOLDER}\b",
        words,
        re.I,
    )
    bare = _strip(words)
    if new:
        rest = words[new.end() :].strip()
        inside = None
        if m := re.fullmatch(rf"(?:{_IN} (?P<a>.+?) )?{_CALLED} (?P<name>.+?)(?: {_IN} (?P<b>.+))?", rest, re.I):
            inside = _place(m["a"] or m["b"], True) or _bare(m["a"] or m["b"]) if m["a"] or m["b"] else None
            if (m["a"] or m["b"]) and inside is None:
                return None
            return Place(name=_name(m["name"]), new=True, inside=inside)
        if (m := re.fullmatch(rf"{_IN} (.+)", rest, re.I)) and (inside := _place(m[1], True) or _place(m[1])):
            return Place(new=True, inside=inside)  # "another folder inside of Media"
        return None
    low = bare.lower()
    known = re.sub(rf"\s+{_FOLDER}$", "", low)
    if known in _PLACES:
        if (
            known in ("home", "public", "document", "download", "music", "movies", "pictures", "icloud")
            and known == low
            and sure
        ):
            return (
                Place(known=_PLACES[known])
                if known in ("music", "movies", "pictures") and re.match(r"my\b", words, re.I)
                else None
            )
        return Place(known=_PLACES[known])
    # "The Calc 3 folder in Documents", "Homework on my desktop"
    for m in reversed(list(re.finditer(rf"\s+{_IN}\s+", bare, re.I))):
        outer = _place(bare[m.end() :], True)
        if outer is None and re.search(rf"\w {_FOLDER}$", bare[: m.start()], re.I) and re.search(r"in", m[0], re.I):
            outer = _place(bare[m.end() :])  # "the exports folder in To Run Free"
        inner = _place(bare[: m.start()], False) if outer else None
        if outer and inner and not (inner.there or inner.here or inner.known is not None):
            maybe = inner.maybe or re.match(rf"an? {_FOLDER} {_CALLED} ", words, re.I) is not None
            return replace(inner, inside=_innermost(inner.inside, outer), maybe=maybe)
    if (
        m := re.fullmatch(rf"{_FOLDER} {_CALLED} (.+)", bare, re.I)
        or re.fullmatch(rf"(.+?) {_FOLDER}", bare, re.I)
        or re.fullmatch(rf"{_FOLDER} (.+)", bare, re.I)
    ):
        name = _name(m[1])
        maybe = re.match(rf"an? {_FOLDER} {_CALLED} ", words, re.I) is not None
        return Place(name=name, maybe=maybe) if name and not re.search(rf"\b{_FOLDER}\b", name, re.I) else None
    return None if sure or not bare else Place(name=_name(bare))


def _bare(words: str) -> Place | None:
    """ "... a new folder called A in Movies": the folder, not the app."""
    low = _strip(words).lower()
    return Place(known=_PLACES[low]) if low in ("movies", "music", "pictures") else None


def _innermost(inner: Place | None, outer: Place) -> Place:
    return outer if inner is None else replace(inner, inside=_innermost(inner.inside, outer))


def _name(words: str) -> str:
    return words.strip(" ,.!?\"'\u201c\u201d")


def _kind(word: str) -> str:
    low = word.lower().strip()
    if m := re.fullmatch(rf"\.?({'|'.join(_EXTENSIONS)})(?: {_OF_IT}s?|s)?", low):
        return "pdf" if m[1] == "pdf" else "zip" if m[1] == "zip" else f".{m[1]}"
    return _KIND_WORDS.get(low) or _KIND_WORDS.get(low.removesuffix("s")) or ""


# "The document title", "the file tab", "the PDF text": something in a window. "The title PDF" is a file.
_OF_A_WINDOW = re.compile(
    r"(?:buttons?|links?|icons?|tabs?|menus?|windows?|title|text|section|outline|quality|page|bar|box|field|settings?|options?|converters?|readers?|viewers?|editors?)", re.I
)
_NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}


@lru_cache(512)
def _what(words: str) -> What | None:
    """The files that `words` name, with the folder they are in when it is said."""
    words = words.strip(" ,.!?")
    if not words:
        return None
    words = re.sub(r"^(?:what(?:'s| is)|(?:all (?:of )?)?(?:the )?contents) (?:in|inside|of|inside of) (?=\w)", "everything in ", words, flags=re.I)
    if re.fullmatch(r"it|them|that one", words, re.I):
        return What(before=True)
    if _SELECTED.fullmatch(words):
        return What(selected=True)
    for m in reversed(list(re.finditer(rf"\s+{_IN}\s+", words, re.I))):
        its = re.search(rf" {_FOLDER}$", words[: m.start()], re.I) and re.search(
            "in", m[0], re.I
        )  # "the Media folder in To Run Free"
        if (
            source := _place(words[m.end() :], sure=not (its or re.search(r"from|out of|off", m[0], re.I)))
        ) and not source.new:
            inner = _what(words[: m.start()])
            return replace(inner, source=_innermost(inner.source, source)) if inner and not inner.before else None
    if (
        m := re.fullmatch(
            rf"(?P<w>everything|(?:every|each)(?: single)? {_KIND}|all (?:of )?(?:the |my |those |these )?{_KINDS_MANY}|(?:the|those|these) (?:files|folders|pdfs|documents|screenshots)) (?:in|inside(?: of)?) (?P<s>.+)",
            words,
            re.I,
        )
    ) and (source := _place(m["s"])):
        return replace(_what(m["w"]), source=source)
    bare = re.sub(r"^that (?=\w)", "", _strip(words), flags=re.I)  # "that essay"; "this essay" is the one they look at
    if m := re.fullmatch(
        rf"(?P<k>{_KIND}) (?:that )?i(?:'ve| have)? (?:just |last )+(?:downloaded|saved|made|took|added|got)",
        bare,
        re.I,
    ):
        return What(kind="download" if _kind(m["k"]) == "file" else _kind(m["k"]), newest=1)
    if re.fullmatch(r"everything|all(?: of (?:it|them))?", bare, re.I):
        return What(kind="item", every=True)
    if m := re.fullmatch(
        rf"(?:(?:all|every|each)(?: single)?(?: of)?(?: the| my| these| those)? )?(?P<k>{_KINDS_MANY}|{_KIND})"
        rf"(?: (?:with|that have|that has|containing|that contain|that contains|{_CALLED}|that say|about) (?:the words? )?(?P<n>.+?)(?: in (?:the|their|its) names?)?)?",
        bare, re.I,
    ):  # fmt: skip
        many = re.match(r"(?:all|every|each)\b", bare, re.I) or re.fullmatch(_KINDS_MANY, m["k"], re.I)
        kind = _kind(m["k"])
        if many:
            return What(name=_name(m["n"] or ""), kind=kind, every=True) if kind else None
        return What(name=_name(m["n"]), kind=kind) if kind and m["n"] else None  # "the file": which one?
    if m := re.fullmatch(
        rf"(?:(?:most recent(?:ly)?(?: downloaded| added)?|newest|latest|last) )(?:(?P<n>\d{{1,2}}|{'|'.join(_NUMBERS)}) )?(?P<k>{_KINDS_MANY}|{_KIND})(?: i (?:took|downloaded|made|saved))?",
        bare, re.I,
    ):  # fmt: skip
        n = int(m["n"]) if (m["n"] or "").isdigit() else _NUMBERS.get((m["n"] or "one").lower(), 1)
        kind = _kind(m["k"])
        return What(kind=kind, newest=max(1, n)) if kind else None
    if re.search(r"\band (?:the|my) ", bare, re.I):  # "the lab report and the essay": `Files.find` takes it apart
        return What(name=_name(bare))
    if m := re.fullmatch(rf"(?P<n>.+ and .+) (?P<k>{_KINDS_MANY})", bare, re.I):  # "the Calc 3 and Physics folders"
        return What(name=_name(m["n"]), kind=_kind(m["k"]))
    if m := re.fullmatch(
        rf"(?:(?:all|every|each|both|the (?:two|three|four|five))(?: single)?(?: of)?(?: the| my| these| those)? |(?:two|three|four|five) )?(?P<n>.+?) (?P<k>{_KINDS_MANY}|ones)",
        bare,
        re.I,
    ):
        return What(
            name=_name(m["n"]), kind=_kind(m["k"]) or "item", every=True, said=_name(bare)
        )  # "the vibe test JPEGs"
    if m := re.fullmatch(rf"(?P<n>.+?) (?P<k>{_KIND})", bare, re.I):  # "the homework pdf", "the Calc 3 folder"
        return What(name=_name(m["n"]), kind=_kind(m["k"]))
    if m := re.fullmatch(rf"(?P<k>{_KIND}) (?P<n>.+)", bare, re.I):  # "the file homework.pdf"
        if _OF_A_WINDOW.fullmatch(m["n"]):
            return None
        return What(name=_name(m["n"]), kind=_kind(m["k"]))
    if m := re.fullmatch(rf"(?:all )?(?P<c>\d{{1,2}}|both|{'|'.join([*_NUMBERS][2:])})(?: of)?(?: (?:the|my|those|these))? (?P<n>\S.*[^\Ws]s)", bare, re.I):
        n = 2 if m["c"].lower() == "both" else int(m["c"]) if m["c"].isdigit() else _NUMBERS[m["c"].lower()]
        return What(name=_name(m["n"]), said=_name(bare), count=n) if n > 1 else What(name=_name(bare))
    if not _NOT_A_FILE.search(bare) and not re.search(r"\be-?mails?\b", bare, re.I) and (m := re.fullmatch(r"all (?:of )?(?:the |my |those |these )?(?P<n>\S.*[^\Ws]s)", bare, re.I)):
        return What(name=_name(m["n"]))
    return What(name=_name(bare))


_MOVES = r"(?:move|put|drag|drop|place|transfer|send|stick|throw)"
_SHOWS = (
    r"(?:open(?: up)?|go (?:on |in)?to|go in(?:side)?|navigate (?:in)?to|take me (?:in)?to|bring me to|show(?: me)?|bring up|pull up|find(?: me)?|locate|reveal"
    r"|look for|where(?:'s| is| are)|get me to|switch to)"
)
_MAKES = r"(?:make|create|add|start)"
_DROPS = r"(?:delete|trash|remove|throw (?:away|out)|get rid of)"
_COPIES = r"(?:copy|duplicate)"
_VERBS = rf"(?:select|highlight|group|{_COPIES}|{_DROPS}|{_MOVES}|{_SHOWS}|{_MAKES}|rename|new {_FOLDER})"
_SPLIT = re.compile(
    rf"(?:\s*[,.;]+)?\s+(?:and then|and|then|after that,?)\s+(?:then\s+)?(?={_VERBS}\b)|\s*[,.;]+\s+(?={_VERBS}\b)",
    re.I,
)
_BACK = re.compile(
    r"(?:undo|reverse|take back)(?: (?:that(?: (?:move|delete|deletion))?|it|this|the (?:last )?(?:move|delete|deletion)|the rename|(?:moving|deleting) (?:it|them|that)))?"
    r"|(?:restore|undelete) (?:it|them|that|those|(?:that|the) (?:files?|folders?))|(?:get|bring) (?:it|them|that|those|the files?) back|(?:put|move) (?:it|them|that|those|everything|the files?) back(?: (?:again|where (?:it|they) (?:was|were)|there))?",
    re.I,
)
_UP = re.compile(
    rf"(?:go )?(?:up|back)(?: (?:a|one)(?: {_FOLDER}| level)| to the (?:parent|enclosing|previous) {_FOLDER})|(?:open |go to |show )?the (?:parent|enclosing) {_FOLDER}",
    re.I,
)
# Apps with folders of their own: "make a new folder" means one there.
_OWN_FOLDERS = re.compile(r"notes|mail|outlook|reminders|photos|bear|notion|obsidian|code|xcode|teams", re.I)


def _cut(text: str, at: str) -> tuple[str, bool, str]:
    m = re.search(at, text, re.I)
    return (text[: m.start()].strip(), True, text[m.end() :].strip()) if m else (text, False, "")


# "The file menu", "the second file", "how to make a folder", "move on"
_NO_NAME = re.compile(
    r"(?:menu|manager|system|explorer|(?:first|second|third|next|previous|other|last|right|wrong|same)(?: one)?|on|over|up|down|along|around|forward|ahead)"
    r"|(?:how|what|why|when|who) .*|(?:most recent|newest|latest|last) .*|.*\b(?:and|then) (?:turn|click|press|type|open|tell|play|set|change)\b.*", re.I,
)  # fmt: skip


# "Where is the download button", "open the PDF on this page"
_ON_SCREEN = re.compile(r"(?:buttons?|links?|icons?)|(?:on )?(?:this|that) (?:page|site|channel|website|app|screen)", re.I)
_RENAMES = re.compile(r"(?P<what>\brename .+?) (?:to|as|into) (?P<name>.+)", re.I | re.S)


def _elsewhere(said: str) -> bool:
    """Something for another app. The new name of a file is none: "rename the
    selected file to Gmail Background" was taken for sending it "to Gmail"
    and left to the model, which clicked around (20 December)."""
    if m := _RENAMES.search(said):
        more = re.search(r"\b(?:and|then)\b", m["name"], re.I)  # "... to Final and email it"
        said = said[: m.end("what")] + (f" = {m['name']}" if more else "")
    return _ELSEWHERE.search(said) is not None


# With another app in front, "rename the essay to X" is about a file; "rename the tab" is not.
_PAPER = re.compile(
    rf"\b(?:essay|resume|cv|cover letter|report|homework|assignment|worksheet|syllabus|transcript|script|screenplay|invoice|receipt|thesis|paper|draft|handout|poster|budget)$|\.(?:{'|'.join(_EXTENSIONS)})$",
    re.I,
)
# Said without "to", a name shows by its capital or its number: "rename this file real quick" has none.
_A_NAME = re.compile(rf"^(?!(?:this|that|the|my|a|an|for|real|so|because|now|please|then|if|with|using|before|after|tab|sheet|layer|attachment|image|song|playlist|contact|variable|chat|project|channel|{_KIND})\b|\w+ (?:to|as)\b)(?-i:(?=.*[A-Z0-9_]))", re.I)
_SHOWN = rf"(?:this|that|the (?:currently )?(?:selected|highlighted)) (?:{_KIND})"


def _as_rename(said: str, finder: bool) -> str:
    """Other words for "rename WHAT to NAME"."""
    if m := re.fullmatch(r"(?:change|set|update|edit) the (?:file ?)?(?:names?|titles?) (?:of|for|on) (.+?) (?:to|into|as) (.+)", said, re.I):
        return f"rename {m[1]} to {m[2]}"
    if finder:  # the one that is selected, in other words (29 December)
        one = rf"(?:this|that|the selected|the highlighted|it)(?: (?:one|single|{_KIND}))*"
        if m := re.fullmatch(rf"(?:(?:re-?name|change|set|make|update|switch|fix|edit|put) )?(?:the |this |its )?(?:new )?(?:(?:{_KIND}) ?)?(?:name|title)(?: (?:of|for|on) {one})? (?:to|as|into|to be) (.+)|re-?name(?: (?:{_KIND}))? (?:to|as) (.+)", said, re.I):
            return f"rename the selected file to {m[1] or m[2]}"
        if m := re.fullmatch(rf"(?:re-?name|re-?title|call|name|title) {one} (?!to\b|as\b|into\b|back\b)(.+)|(?:(?:re-?name|re-?title|change|make|update|switch|turn|set) {one}(?: name)? )(?:to|into|as|say|be|called|named|be called|be named|to be) (.+)", said, re.I):
            return f"rename the selected file to {m[1] or m[2]}" if m[2] or _A_NAME.search(m[1]) else said
    said = re.sub(r"^(?:re-?label|re-?title|redesignate) (?=.+ (?:to|as) )", "rename ", said, flags=re.I)
    said = re.sub(r"^(?:take|get|grab) (.+?) and (?:rename|call|name) (?:them|it) (?:to )?(.+)$", r"rename \1 to \2", said, flags=re.I)
    said = re.sub(r"^i (?:need|want) (.+?) renamed (?:to|as) (.+)$", r"rename \1 to \2", said, flags=re.I)
    # "Change the essay names to draft and final"
    if m := re.fullmatch(r"(?:change|set|make|switch|update) (?:the |my |these |both )?(.+?) (?:file ?)?names (?:to|into|as) (.+)", said, re.I):
        return f"rename the {m[1] + ('' if m[1].endswith('s') else 's')} to {m[2]}"
    # "Change the two invoices to paid and unpaid", "call the three lab reports A, B and C": as many names as there are files
    if (m := re.fullmatch(rf"(?:change|make|call|name|title|label|set|turn|update) ((?:both|all|(?:(?:the|these|those|my) )+(?:{'|'.join(_NUMBERS)}|\d+)) (?:of )?(?:(?:the|these|those|my) )*\S+(?: \S+)??s)(?: (?:to|into|as|say|be|be called|called|named))? (.+)", said, re.I)) and re.search(r",| and ", m[2]):
        return f"rename {m[1]} to {m[2]}"
    if m := re.fullmatch(r"(?:change|set) (.+?)(?:'s|s')(?: file)? ?name (?:to|into) (.+)", said, re.I):
        return f"rename {m[1]} to {m[2]}"
    if finder and (m := re.fullmatch(rf"(?:rename|call|name) ({_SHOWN}) (?!to\b|as\b|into\b|back\b)(.+)", said, re.I)) and _A_NAME.search(m[2]):
        return f"rename {m[1]} to {m[2]}"
    return said


# "Can I have you rename ...", "do you mind renaming ...", "would it be alright if you renamed ...", "um, can you like rename ..."
_ASKS_RENAME = re.compile(
    r"^(?:(?:hey|yo|so|like|wait|um|uh|ok|okay|please|also)[\s,]+)*(?:(?:(?:can|could|will|would) (?:you|i have you|i get you to)|would it be (?:ok|okay|alright|all right|possible) (?:to|if you)|(?:would|do) you mind(?: if you)?|i (?:think i )?(?:should|need to|want to|want you to|need you to|have to)|heyya|i was thinking|i'll|i will|let's|just|go ahead and|please|like)[\s,]+)*"
    r"(?P<verb>re-?nam(?:e|ed|ing))\b[\s,]+", re.I
)
_NUMBERED = rf"(?: (?:\d+|[a-z]|{'|'.join(list(_NUMBERS)[1:])}))?"
_BECOMES = re.compile(rf"(?:change|switch|update|turn|make|set|swap|fix|edit|call|name|title|modify|adjust|relabel|label|rebrand|convert|transform|map|reassign) (?=.+ \d|(?:the |my |these |those )*(?:both|{'|'.join(list(_NUMBERS)[2:])}) )", re.I)
_TO = r" (?:to|as|into) "


def _pairs(said: str, turns: bool) -> list[tuple[str, str]]:
    """ "A to B, C to D and E to F" of a rename: [(A, B), (C, D), (E, F)]. A part without "to" belongs to the name before it."""
    out: list[tuple[str, str]] = []
    for part in re.split(r"\s*,\s*(?:and\s+)?(?:then\s+)?|\s+(?:and|plus)\s+(?:then\s+)?", said):
        part = re.sub(r"^(?:also |then |rename )+", "", part, flags=re.I)
        two = re.split(r" (?:to|into|for|as|called|named|be|become|becomes) " if turns else _TO, part, maxsplit=1, flags=re.I)
        if len(two) == 2:
            out.append((two[0], two[1]))
        elif out:
            out[-1] = (out[-1][0], said[said.index(out[-1][1]) : said.index(part, said.index(out[-1][1])) + len(part)])
        else:
            return []
    return out


def _is_paper(name: str) -> bool:
    """ "Lab Report 1", "the essays", "notes.txt": a file's name without the word "file"."""
    return bool(_PAPER.search(name) or _PAPER.search(re.sub(rf"{_NUMBERED}$", "", name, flags=re.I)) or _PAPER.search(name.removesuffix("s")))


_AND_SO_ON = re.compile(r"[\s,]+(?:and\s+so\s+(?:on|forth)|et\s*c(?:etera)?\.?)$", re.I)
_COUNTS_ON = {**{str(n): n for n in range(1, 100)}, **{w: n for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}}


def _with_its_words(names: tuple[str, ...], on: bool) -> tuple[str, ...]:
    """ "Trip 1, 2, 3" is Trip 1, Trip 2 and Trip 3; "Trip 1, 2 and so on" is Trip, counted up."""
    if not names or (m := re.fullmatch(r"(.*\S)\s+(\w+)", names[0])) is None or (first := _COUNTS_ON.get(m[2].lower())) is None:
        return names
    if [_COUNTS_ON.get(n.lower()) for n in names[1:]] != list(range(first + 1, first + len(names))):
        return names
    if on and first == 1:
        return (m[1],)
    return (names[0], *(f"{m[1]} {n}" for n in names[1:]))


def _rename_several(said: str, finder: bool) -> list[Step] | None:
    """ "Rename the three lab reports to week one, week two and week three", "rename Lab 1 to A and Lab 2 to B" (29 December: the
    model clicked about in Finder for 38 s for the first, said that it was done, and nothing had a new name)."""
    renames, turns = re.match(r"rename ", said, re.I), _BECOMES.match(said)
    if not renames and not turns:
        return None
    pairs = _pairs(said[(renames or turns).end() :], not renames)
    if len(pairs) > 1:
        first = {w for w in words_of(pairs[0][0]) if len(w) > 2} - {"the", "file", "and"}
        alike = all(first & set(words_of(what)) for what, _ in pairs)
        if (alike or not renames) and (renames or all(re.search(rf"\d$|^(?:the |my |these |those )*(?:both|{'|'.join(list(_NUMBERS)[2:])}) ", what, re.I) and _is_paper(what) for what, _ in pairs)) or renames and all(_is_paper(what) for what, _ in pairs):
            steps = [step for what, name in pairs for step in _rename_several(f"rename {what} to {name}", finder) or [_step(f"rename {what} to {name}", finder, "", True)]]
            return steps if all(steps) else None
    if not renames:
        return None
    if (m := re.fullmatch(r"rename (?P<what>.+?) (?:to|as|into) (?P<name>.+)", said, re.I)) is None:
        return None
    what, many = _what(m["what"]), re.sub(r"(?<=[^\Ws])s$", "", re.sub(r" (?:in|on|from) .+$", "", m["what"], flags=re.I))
    several = what is not None and (what.count > 1 or what.every or what.selected and re.search(r"(?<!thi)s$|^these\b|^those\b", m["what"], re.I) or _PAPER.search(many) and many != m["what"])
    if not several or what.before or _NOT_A_FILE.search(m["what"]) or not finder and (what.selected or not (what.kind or what.source or _PAPER.search(many))):
        return None
    wanted, on = _AND_SO_ON.subn("", m["name"])
    names = tuple(n for n in (_name(n) for n in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", wanted)) if n)
    names = _with_its_words(names, bool(on))
    return [Step("rename", what=what, names=names, name=names[0])] if names else None


# "The most recent shoot folder": a name like any other
_A_SHOOT = re.compile(r"(?:most recent|newest|latest|last) (?:photo |video |film )?shoot", re.I)


def _step(said: str, finder: bool, app: str, first: bool) -> Step | None:
    step = _read_step(said, finder, app, first)
    if step is not None and step.do != "create":
        names = [step.what.name if step.what else ""]
        place = step.to
        while place is not None:
            names.append(place.name)
            place = place.inside
        if any(_NO_NAME.fullmatch(n) and not _A_SHOOT.fullmatch(n) for n in names if n):
            return None
        if step.do in ("show", "select") and any(_ON_SCREEN.fullmatch(n) for n in (*names, step.what.source.name if step.what and step.what.source else "")):
            return None
    return step


_TO_TRASH = re.compile(
    rf"(?:{_MOVES}|toss) (?P<w>.+?) (?:(?:to|in|into) (?:the |my )?(?:trash(?: can)?|bin)|away|out)", re.I
)
_FOR_GOOD = re.compile(
    r"\b(?:permanent\w*|forever|for good|immediately|completely|trash|bin|except|but|not|unless|older|bigger|larger|duplicates?)\b",
    re.I,
)


def _trash_step(said: str, finder: bool) -> Step | None:
    """ "Delete the highlighted file", with Finder in front. A small model
    pressed cmd+delete four times for it (19 December), each time on the next file."""
    said = said.strip(" ,.!?")
    m = re.fullmatch(rf"{_DROPS} (?P<w>.+)", said, re.I) or _TO_TRASH.fullmatch(said)
    if m is None or not finder:
        return None
    w = m["w"]
    if _FOR_GOOD.search(w) or _ELSEWHERE.search(w):
        return None
    if re.fullmatch(rf"the (?:{_KIND}|{_KINDS_MANY})", w, re.I):
        return Step("trash", what=What(selected=True))
    what = _what(w)
    if what is None or _NOT_A_FILE.search(w) and not what.kind:
        return None
    return Step("trash", what=what)


def _read_step(said: str, finder: bool, app: str, first: bool) -> Step | None:
    # "Group the vibe test files", "make a folder with the vibe test files in it", "new folder with selection"
    said = re.sub(r"\s+(?:all )?together\b(?=$| (?:in|into)\b)", "", said, flags=re.I)
    if m := (
        re.fullmatch(r"group (?P<w>.+) into (?P<to>.+)", said, re.I)
        or re.fullmatch(r"group (?P<w>.+?)(?: (?:in|into) (?P<to>.+))?", said, re.I)
    ):
        said = f"move {m['w']} into {m['to'] or 'a folder'}"
    elif m := re.fullmatch(
        rf"(?:{_MAKES}(?: me)? )?(?P<f>(?:an? )?(?:new )?{_FOLDER}(?: {_CALLED} .+?)?) (?:with|out of|from) (?P<w>(?:all|every|these|this|those|the|my|selection)\b.*?)(?: (?:in|inside)(?: of)? it)?",
        said,
        re.I,
    ):
        folder = m["f"] if re.match(r"an? ", m["f"], re.I) else f"a {m['f']}"
        said = f"move {m['w']} into {folder}"
    if m := re.fullmatch(r"(?:select|highlight) (?P<w>.+)", said, re.I):
        what = _what(m["w"])
        named = what is not None and (what.kind or what.source or finder) and not (what.selected or what.before)
        if what is not None and what.kind == "item" and not (what.name or what.source):
            return None  # "select all" is a key
        if what is not None and re.match(r"(?:all|everything) (?:and|then)\b", what.name, re.I):
            return None  # "select all and copy"
        return Step("select", what=what) if named and not (_NOT_A_FILE.search(m["w"]) and not what.kind) else None
    said = said.strip(" ,.!?")
    if finder and _UP.fullmatch(said):
        return Step("up")
    if m := re.match(rf"(?:{_MAKES}(?: me)?(?: an?| another| the)?(?: new| empty)*|new) {_FOLDER}\b", said, re.I):
        # "... in Documents called Physics", "... called Physics in Documents"
        before, called, name = _cut(said[m.end() :].strip(), rf"\b{_CALLED}\b")
        where = None
        if before:
            m = re.match(rf"{_IN} ", before, re.I)
            where = _place(before[m.end() :], True) if m else None
            if where is None:
                return None
        elif called:
            for m in re.finditer(rf" {_IN} ", name, re.I):
                if where := _place(name[m.end() :], True):  # not "a folder called Notes on Biology"
                    name = name[: m.start()]
                    break
        if (
            called
            and not name
            or len(name.split()) > 8
            or re.search(r"\b(?:with all|with my|for all|and)\b", name, re.I)
        ):
            return None
        if where is None and first and not finder and (not name or _OWN_FOLDERS.search(app)):
            return None
        return Step("create", to=where, name=_name(name))
    if m := re.fullmatch(r"rename (?P<what>.+?) (?:to|as|into) (?P<name>.+)", said, re.I):
        what = _what(m["what"])
        if finder and (
            first and what is not None and what.before or re.fullmatch(rf"the (?:{_KIND})", m["what"], re.I)
        ):
            what = What(selected=True)  # "rename it", "rename the file", with Finder in front
        if what is not None and what.selected and not finder:
            return None
        if (
            what is None
            or what.every
            or not (what.kind or what.source or what.before or finder or _is_paper(m["what"]))
            or _NOT_A_FILE.search(m["what"])
            and not what.kind
        ):
            return None
        return Step("rename", what=what, name=_name(m["name"]))
    if step := _copy_step(said, finder, first):
        return step
    if m := re.fullmatch(rf"(?P<verb>{_MOVES}) (?P<rest>.+)", said, re.I):
        return _move(m["verb"].lower(), m["rest"], finder, first)
    if m := re.fullmatch(
        rf"(?P<verb>{_SHOWS}) (?P<rest>.+?)(?P<f> (?:in|on|using|with) (?:the )?finder)?(?: for me)?", said, re.I
    ):
        return _show(m["verb"].lower(), m["rest"], finder, bool(m["f"]), first)
    return None


_A_COPY = re.compile(
    rf"(?:{_MAKES}|{_MOVES}|save)(?: me)? (?:an? |another )?(?:copy|copies|duplicate) of (?P<w>.+?)(?P<to> {_INTO} .+)?", re.I
)

_A_COPY_OF = (  # "make a copy of the notes in Calc 3 in a new folder called Backup" is read like "copy the notes ..."
    rf"^(?:(?:{_MOVES}|save) (?:an? |another )?(?:copy|copies|duplicate) of (?=.+ {_INTO} )"
    rf"|{_MAKES} (?:an? |another )?(?:copy|copies|duplicate) of (?=.+ {_INTO} (?:an?|the) new {_FOLDER} ))"
)


def _copy_step(said: str, finder: bool, first: bool) -> Step | None:
    """ "Copy the essay to my desktop", "duplicate the resume": files on this Mac. Cards are read in `card_request`.
    Text is copied more often than files, so it has to be clear that a file is meant."""
    if re.search(rf"{_DISK}|{_A_CARD}|\bpaste\b", said, re.I) or _SHOOT.search(said):
        return None
    sure = re.search(rf"\b(?:to|into|in|on|onto) .*\b(?:{_FOLDER}|desktop|downloads)\b", said, re.I) is not None  # nobody copies text to a folder
    m = re.fullmatch(rf"(?P<verb>{_COPIES}) (?P<rest>.+)", said, re.I)
    if m is None:
        return None
    beside = m["verb"].lower() == "duplicate" and not re.search(r"\b(?:to|into|onto)\b", m["rest"], re.I)
    step = None if beside else _move("move", m["rest"], finder, first)
    if beside and (what := _what(m["rest"])) and not _NOT_A_FILE.search(m["rest"]):
        step = Step("move", what=replace(what, selected=True, before=False) if what.before and first and finder else what)
    if step is None or step.what is None or step.what.container or _ON_SCREEN.fullmatch(step.what.name):
        return None
    what = step.what
    named = what.kind or what.source or what.before and not first or _FILE_WORD.search(what.name)
    named = named or any(_PAPER.search(n) for n in re.split(r",| and ", what.name))
    if not (finder or (named or sure) and not what.selected) or what.every and not (finder or what.source or what.name):
        return None
    return replace(step, do="copy")


def _later_cut(rest: str, cuts: list[re.Match], cut: re.Match) -> bool:
    return any(
        (what := _what(rest[: c.start()])) is not None and what.source and _place(rest[c.end() :], True) for c in cuts if c.start() > cut.start()
    )


def _move(verb: str, rest: str, finder: bool, first: bool) -> Step | None:
    cuts = list(re.finditer(rf"\s+{_INTO}\s+", rest, re.I))
    strong = [c for c in cuts if re.fullmatch(r"to|into|onto|over to", c[0].strip(), re.I)]
    # "Move A in B to C": the last "to". "Put A in B": the first that leaves a folder.
    for cut in [*reversed(strong), *(c for c in cuts if c not in strong)]:
        if re.search(rf"(?:(?:^|\s)(?:{_INTO}|of|from)(?: the| my)?|[>/]|\bslash)$", rest[: cut.start()], re.I):
            continue  # "into the To Run Free folder"
        said_what, said_to = rest[: cut.start()], rest[cut.end() :]
        source = None
        if m := re.fullmatch(r"(.+?) (?:from|out of) (.+)", said_to, re.I):  # "to Documents from Downloads"
            if (source := _place(m[2])) is not None:
                said_to = m[1]
        made = not first and _THAT_FOLDER.fullmatch(said_what.strip()) is not None
        what, to = What(container=True) if made else _what(said_what), _place(said_to, True)
        if what is None:
            continue
        if what.every and not (what.name or what.source) and cut not in strong and _later_cut(rest, cuts, cut):
            continue  # "everything on my desktop in the Old Stuff folder"
        sure = to is not None
        if to is None:
            to = _place(said_to)
        if to is None or to.there and first:
            continue
        filed = bool(what.kind or what.source or _FILE_WORD.search(said_what))
        if not sure and not made and not (verb in ("move", "drag", "drop", "transfer") and (filed or finder)):
            continue
        if _NOT_A_FILE.search(said_what) and (
            not filed or not what.kind and re.match(r"(?:all|every|each)\b", what.name, re.I)
        ):
            return None  # "all the emails from Sarah"
        if what.selected and not finder:
            return None  # "put this on my desktop", said in another app
        if what.before and first:
            if not finder:
                return None
            what = What(selected=True)
        if source is not None:
            what = replace(what, source=source)
        return Step("move", what=what, to=to)
    return None


# "The most recent pdf in downloads" is no folder of that name
_NEWEST = re.compile(rf"(?:the |my )?(?:most recent|newest|latest|last) (?:(?:\d{{1,2}}|{'|'.join(_NUMBERS)}) )?(?!{_FOLDER}\b)(?:{_KINDS_MANY}|{_KIND})\b", re.I)


def _show(verb: str, rest: str, finder: bool, said_finder: bool, first: bool) -> Step | None:
    opens = verb.startswith("open")
    rest = re.sub(
        r"^(?:what(?:'s| is)|everything(?: that's)?|(?:the )?contents|all (?:the )?files) (?:inside |in |of |on )+(?=\w)",
        "",
        rest,
        flags=re.I,
    )
    if re.fullmatch(r"(?:the )?finder(?: app| window)?", rest, re.I):
        return Step("show", to=Place(here=True))
    if (
        re.match(r"(?:an?|some|any) ", rest, re.I)
        or re.search(r"\b(?:of|about|new) ", rest, re.I)
        and not _place(rest, True)
    ):
        return None  # "a picture of a cat"
    place = _place(rest, True)
    if place is not None and not place.new and not _NEWEST.match(rest):
        bare = place.known is not None and place.inside is None and not re.search(rf"\b{_FOLDER}\b", rest, re.I)
        if opens and bare and first and not said_finder:
            return None  # "open Downloads" opens it already
        itself = re.fullmatch("it|that|them", rest, re.I) is not None  # not "that folder"
        return Step("show", to=place, opens=opens and itself and not said_finder, name="it" if itself else "")
    if said_finder or (finder or not first) and re.match(r"go|navigate|take|open", verb) and not (opens and first):
        if (place := _place(rest)) is not None and not place.new and not _NEWEST.match(rest):
            return Step("show", to=place)
    what = _what(rest)
    if (
        what is None
        or what.selected
        or what.before
        or what.every
        or not what.kind
        or what.kind == "folder"
        and not what.newest
    ):
        return None
    if what.kind in ("video", "picture", "song") and not (what.source or said_finder):
        return None
    if what.kind in ("document", "presentation", "recording", "item") and not (what.source or finder or said_finder):
        return None  # "show me the latest video" is not about files
    return Step("show", what=what, opens=opens)


_NEW_ONE = rf"(?:an? )?(?:new |single |separate )*{_FOLDER}(?: {_CALLED} (?:(?! and ).)+?)?"
# "Get all the files in X, make a new folder with all of them"
_GATHER = re.compile(
    rf"^(?:take|get|grab|select|highlight|find|collect|gather) (?P<w>.+?)(?:\s*,\s*(?:and )?(?:then )?| and (?:then )?| then )"
    rf"(?:{_MAKES}(?: me)? (?P<f>{_NEW_ONE}) (?:with|out of|from|for|containing) (?:all (?:of )?)?(?:them|those|these)(?: files)?(?: (?:in|inside)(?: of)? it)?"
    rf"|(?:put|move|place|drop) (?:all (?:of )?)?(?:them|those)(?: all)? (?:in|into|inside(?: of)?) (?P<g>{_NEW_ONE}))(?=$|[,.]| and | then )",
    re.I,
)
# "Take these files and make a new folder called Media": they go in it
_GATHER_BARE = re.compile(
    rf"^(?:take|get|grab|select|highlight|collect|gather) (?P<w>(?:(?!\b(?:and|then)\b)[^,.])*?\b(?:{_KINDS_MANY}|everything)\b(?:(?!\b(?:and|then)\b)[^,.])*?)(?:\s*,\s*(?:and )?(?:then )?| and (?:then )?| then )"
    rf"{_MAKES}(?: me)? (?P<f>(?:an? )?(?:new |single |separate )*{_FOLDER} {_CALLED} (?:(?! (?:and|with|for|from) )[^,.])+?)(?P<g>)(?=$|(?:[,.]\s*| )(?:and |then )*{_MOVES} (?:that|it|the)\b)",
    re.I,
)
# "To the media page? Media folder?": the last one counts
_CORRECTED = re.compile(
    rf"\b(to|into|in) [^?]{{1,40}}\?\s+(?:(?:no|sorry|i mean|i meant|uh|um)[\s,]+)*(?=(?:(?:the|my) )?[^?]{{1,40}} {_FOLDER}$)",
    re.I,
)


def _gathered(m: re.Match) -> str:
    folder = m["f"] or m["g"]
    return f"move {m['w']} into {folder if re.match(r'an? ', folder, re.I) else f'a {folder}'}"


def _by_name(part: str, steps: list[Step]) -> str:
    """ "Put the essay in Old", after "make a folder called Old": a folder for sure."""
    names = set()
    for step in steps:
        names |= {n for path in step.paths for n in path} | ({step.name} if step.do in ("create", "rename") else set())
        to = step.to
        while to is not None:
            names |= {to.name} if to.new or to.maybe else set()
            to = to.inside
        if step.do == "move" and step.what.kind == "folder":
            names.add(step.what.name)
    for name in sorted(filter(None, names), key=len, reverse=True):
        part = re.sub(
            rf"\b(in|into|inside(?: of)?|to|from|out of) (?:the )?({re.escape(name)})(?=$|\s*,|\s+(?:and|then|for|numbered|{_CALLED})\b)",
            r"\1 the \2 folder",
            part,
            flags=re.I,
        )
        part = re.sub(
            rf"^((?:{_MOVES}|rename) )(?:the )?({re.escape(name)})(?= (?:{_INTO}|as) )",
            r"\1the \2 folder",
            part,
            flags=re.I,
        )
    return part


def _the_one_before(part: str, last: Step) -> str:
    """ "That smaller media", after "into a folder called media", is that folder;
    so is "it" after several files went into a new one."""
    to = last.to if last.do == "move" and (last.to.new or last.to.maybe) else None
    name = last.name if last.do == "create" else to.name if to else ""
    if name:
        part = re.sub(
            rf"(?<= )(?:that|the)(?: (?:small|smaller|little|inner|new|same))* {re.escape(name)}(?: {_FOLDER})?(?= {_INTO} )",
            "that folder",
            part,
            count=1,
            flags=re.I,
        )
    if to and (last.what.every or last.what.container) or last.do == "move" and last.what.container:
        part = re.sub(rf"^({_MOVES}) (?:it|that)(?= (?:{_INTO}) )", r"\1 that folder", part, flags=re.I)
    return part


_DISK = rf"(?:{cards.CARD}|{cards.DRIVE})"
_DISK_NAME = re.compile(
    rf"\b(?P<d>(?:(?!(?:my|the|this|that|an?|from|off|of|on|in|into|inside|to|and|inserted|insert|have|put|plugged|got|just|all|your)\b)[\w']+ ){{0,4}}{_DISK})",
    re.I,
)
# "Today's shoot", "the clips I filmed yesterday": on the card that is in, whether or not it is mentioned
_SHOT = r"(?:shot|filmed|recorded|took|taken|captured)"
_SHOOT = re.compile(
    rf"\b(?:(?:today|yesterday|tonight|{'|'.join(cards._WEEK)})(?:'?s)?|(?:my|the|this|that|our|last|latest|newest|most recent|recent|morning|afternoon|evening|night)(?:'s)?) (?:photo |video |film )?(?:shoot|filming|footage|shooting)\b"
    rf"|\b(?:today|yesterday|{'|'.join(cards._WEEK)})'?s (?:videos?|clips?|photos?|pictures?|recordings?|files)\b"
    rf"|\b(?:videos?|clips?|photos?|pictures?|footage|files?|everything|what)(?: that)? (?:i|we)(?:'ve| have)? (?:just |already )?{_SHOT}\b"
    rf"|\b(?:videos?|clips?|photos?|pictures?|footage)(?: from| of)? (?:today|yesterday|last night|(?:last )?(?:{'|'.join(cards._WEEK)})|(?:the )?\d{{1,2}}(?:st|nd|rd|th)\b|(?:january|february|march|april|may|june|july|august|september|october|november|december) \d)"
    rf"|\b{_SHOT} (?:today|yesterday|this (?:morning|afternoon|evening)|last night|on {'|on '.join(cards._WEEK)})\b",
    re.I,
)
_MONTHS = "january february march april may june july august september october november december".split()
_ORDINALS = {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth"
    " twenty-first twenty-second twenty-third twenty-fourth twenty-fifth twenty-sixth twenty-seventh twenty-eighth twenty-ninth thirtieth thirty-first".split(), 1)}  # fmt: skip
_NTH = rf"(?:\d{{1,2}}(?:st|nd|rd|th)|{'|'.join(sorted(_ORDINALS, key=len, reverse=True))})"
_DAY = re.compile(
    rf"\b(?:(?P<m>{'|'.join(_MONTHS)}) (?:the )?(?P<n>{_NTH}|\d{{1,2}})\b|(?:the )?(?P<n2>{_NTH})(?: of (?P<m2>{'|'.join(_MONTHS)}))?\b"
    rf"|(?P<today>today|tonight|this (?:morning|afternoon|evening))(?:'?s)?\b|(?P<yesterday>yesterday|last night)(?:'?s)?\b|(?:last )?(?P<week>{'|'.join(cards._WEEK)})(?:'?s)?\b"
    rf"|(?P<last>(?:last|latest|newest|most recent) (?:photo |video |film )?(?:shoot|filming|shooting|day|session|footage)|just {_SHOT}))(?:'?s)?",
    re.I,
)
_DISK_COPY = re.compile(
    r"\b(?:copy|copied|import|transfer|move|take|put|get|grab|collect|gather|offload|off-load|unload|back up|backup|pull|bring|save|download|drag|upload|dump|load|make|create|throw|stick|drop|store|place|send|add)\b",
    re.I,
)
_DISK_VERB = r"(?:copy|import|transfer|move|take|put|get|grab|collect|gather|offload|pull|bring|save|drag|dump|make|create|go|open)"
_DISK_WIPE = re.compile(r"\b(?:delete|erase|wipe|format|reformat|empty|clear|remove|get rid of)\b", re.I)
_NOT_WIPE = re.compile(
    r"[\s,.]*\b(?:but |and )?(?:do not|don't|never|without) (?:delet|eras|remov|format|wip|clear)\w*[^,.]*", re.I
)
_FRESH_FOLDER = re.compile(
    rf"(?:(?:,?\s*(?:and |then )*\b(?:{_MAKES}|have|with|as)(?: me)?|\s*\b(?:in|into|inside(?: of)?|to))? (?:an?|one|its own|their own|the|another)(?= (?:(?:brand )?new|single|separate|big)? ?{_FOLDER}\b)|,?\s*\b(?:{_MAKES}))"
    rf"(?P<a> (?:brand )?new| single| separate| big)* {_FOLDER}\b(?: for (?:it|them|that|these|those|this|all of (?:it|them)))?(?:,? (?:and )?(?:{_CALLED}|call it|name it) (?P<n>[^,.]+?)(?=$|[,.]| (?:in|on|into|inside|within|under|and|then)\b| with (?:it|them|that|these|those|all|the)\b)(?: with (?:all (?:of )?)?(?:it|them|that|these|those|the)(?: {_KINDS_MANY})?(?: (?:in|inside)(?: of)? (?:it|there))?)?)?",
    re.I,
)
# What is not read here: some of the files only, or an app to put them in.
_DISK_OTHER = re.compile(
    r"\b(?:except|only|longer|shorter|bigger|larger|smaller|before|after|since|between|older|newer|week|month|year|duplicates?"
    r"|premiere|final cut|davinci|resolve|lightroom|imovie|capcut|after effects|photoshop|eject|rename|edit|convert|play|watch|tell|space|size|price|buy)\b",
    re.I,
)
_DISK_KINDS = (
    ("video", r"videos?|clips?|footage|movies?|recordings?|recorded|filmed|filming"),
    ("picture", r"photos?|pictures?|images?|pics?|stills?"),
    ("sound", r"audio|sounds?"),
)
# "The NEFs", "JPEG photos", "MP4 files": the endings a camera uses
_CAMERA_END = re.compile(
    rf"\b(?P<e>{'|'.join(sorted({*cards.VIDEOS, *cards.PICTURES} - {'360', 'insp'}, key=len, reverse=True))})(?:'?s)?\b",
    re.I,
)
_RAW_PHOTOS = re.compile(
    r"\braws\b|\braw (?:photos?|pictures?|images?|pics?|stills?)\b|\b(?:photos?|pictures?|images?|pics?|stills?) in raw\b|\braw(?= (?:and|or|&) )|(?<=and )raw\b",
    re.I,
)
_NOT_MOVED = re.compile(
    r"\b(?:list|schedule|plan|poster|script|storyboard|invoice|summary|story|caption|budget|call sheet|presentation|ready|picture of|about|call|remind\w*|alarm|time|weather|look|break|care|place at|calendar|send|add|take (?:me|us|him|her|them)|get (?:me|us))\b",
    re.I,
)
# What may be left of the words for the files themselves. Any other word means something else is asked for.
_KNOWN = re.compile(
    rf"(?:{_KIND}|{_KINDS_MANY}|{_MOVES}|{_SHOT}|{'|'.join(names for _, names in _DISK_KINDS)}|copy|copied|import|transfer|take|get|grab|collect|gather|offload|off|load|unload|dump|back|backup|up|pull|bring|save|download|upload"
    rf"|make|create|select|folders?|all|every|each|both|everything|of|the|my|our|your|those|these|them|that|this|it|its|there|their|here|which|what|whatever|stuff|things?|contents?|whole|entire|full|complete|structure|card|drive|disk|stick|exact|as|is|are|was|were"
    rf"|i|we|i've|we've|have|has|had|just|already|from|in|on|into|to|out|over|inside|with|and|then|so|please|now|uh|um|for|me|you|can|only|raw|new|single|separate|shoots?|shooting|session|filming|camera|camera's|last|latest|newest|most|recent|\d+"
    rf"|{'|'.join(_NUMBERS)}|together|own|one|ones|go|want|also|too|photo|video|film|want|files'?|raws|eos|alpha|mark|mk|ii|iii|iv|v|am|got|{_CAMERA_END.pattern.replace('?P<e>', '?:')}|{cards.CAMERA})",
    re.I,
)
_WHOLE = re.compile(
    r"\b(?:(?:whole|entire|full|complete) (?:thing|card|drive|disk|stick|folder structure|structure)|back ?up|as it is|folder structure|exact copy|with (?:all )?(?:its|the) folders)\b",
    re.I,
)
_QUESTION = re.compile(r"(?:how|why|what(?:'s| is| are)? (?:the|a|an)|which|should|is|are|does|do|did|when)\b", re.I)
# "Go into it", "open it up", "look inside": the way to the files, not a request of its own
_ON_THE_WAY = re.compile(
    rf"(?:go|look|get|hop|head|dig)(?: on)?(?: over)? (?:in(?:to|side)?|through|to|on)(?: of)?(?: (?:it|there|that|(?:the |my |that |this )?{_DISK}))?|open (?:it|that|(?:the |my |that |this )?{_DISK})(?: up)?|find (?:it|(?:the |my |that |this )?(?:inserted )?{_DISK})", re.I,
)  # fmt: skip
# "I've just inserted a Sony FS5 SD card into my computer", "my SD card is in"
_IT_IS_IN = re.compile(
    r"(?:(?:i|i've|i'd|i just|we|we've|there|there's|there is|my|the|this|that|a|an|it|it's|got|just|inserted|plugged)\b)",
    re.I,
)
_DISK_SHOWS = re.compile(
    rf"(?:{_SHOWS}) (?:me )?(?:what(?:'s| is) )?(?:the (?:files|folders?|contents?|videos?|photos?|pictures?) )?(?:on |in |of |inside |from )?(?:the |my |this |that )?"
    rf"(?P<d>(?!an? |(?:[\w']+ ){{0,4}}?(?:\w+est|cheap\w*|good|new) )(?:inserted )?(?:[\w']+ ){{0,4}}?{_DISK})(?: {_FOLDER}| files)?(?: (?:in|on) (?:the )?finder| for me)*", re.I,
)  # fmt: skip
NEVER_WIPED = "Tantis only copies from a card or drive and never deletes there. Ask for the copy alone, and do the rest in Finder."


def _read_day(words: str) -> tuple[str, str] | None:
    """(the day of the shoot, the other words); None when two days are named."""
    found = list(_DAY.finditer(words))
    days = set()
    for m in found:
        if n := m["n"] or m["n2"]:
            number = int(re.match(r"\d+", n)[0]) if n[0].isdigit() else _ORDINALS[n.lower()]
            month = (m["m"] or m["m2"] or "").lower()
            days.add(f"{_MONTHS.index(month) + 1}-{number}" if month else str(number))
        else:
            days.add((m["week"] or "").lower() or next(k for k in ("today", "yesterday", "last") if m[k]))
    if len(days) > 1:
        days.discard("last")  # "what I just filmed today"
    if len(days) > 1:
        return None
    return (days.pop() if days else ""), _DAY.sub(" ", words)


# "In a folder called Most Recent Shoot" is no word of a shoot
_CALLED_THAT = re.compile(rf"\b{_CALLED} [^,.?!]+?(?=$|[,.?!]| (?:in|on|into|inside|and|then|from|with)\b)", re.I)


# "... the videos from the SD card into a folder called A and the photos into a folder called B"
_AND_THE_OTHERS = re.compile(
    rf",? and (?:then )?(?:(?:put|copy|move) )?(?P<w>(?:all )?(?:the |my )?(?:{'|'.join(names for _, names in _DISK_KINDS)}|raws?|jpe?gs?)) (?P<to>(?:to|into|in|onto|on) .+)$", re.I
)


def _two_goals(said: str) -> list[Step] | None:
    """23 December: all of it went into one folder. [] when the two are not clear."""
    m, disk = _AND_THE_OTHERS.search(said), _DISK_NAME.search(said)
    if m is None or disk is None or disk.start() > m.start():
        return None
    first = said[: m.start()]
    if not re.search(r"\b(?:to|into|onto|in|inside) (?!(?:the |my |this |that )?" + _DISK + r")", first[disk.end() :], re.I) and not re.search(
        r"\b(?:to|into|onto)\b", first[: disk.start()], re.I
    ):
        return None  # "... from the card and the photos in Downloads"
    out = []
    for part in (first, f"copy {m['w']} from the {disk['d']} {m['to']}"):
        steps = card_request(part)
        if not steps or len(steps) != 1 or steps[0].do != "copy":
            return []
        out += steps
    return out


def card_request(said: str) -> list[Step] | None:
    """Showing an SD card or USB drive, or copying from it. "Move" and "take"
    copy too: what is on the card stays there.

    The words come in any order ("I've insert my SD card. Can you go into it and
    make all of the files in there one folder and then move that folder into
    downloads?"), so this looks for the parts: which disk, which files, of which
    day, a new folder or not, and where to."""
    said = _NOT_WIPE.sub("", said).strip(" ,.!?")
    if (two := _two_goals(said)) is not None:
        return two or None
    said = re.sub(
        rf"\bthe [b-z] (?=(?:{_KINDS_MANY}|clips|footage)\b)", "the ", said, flags=re.I
    )  # "the f videos", a slip of the tongue
    disks = [m["d"] for m in _DISK_NAME.finditer(said)]
    camera = None if disks else _CAMERA_SHOT.search(said)
    if camera:  # "today's Canon photos"
        said = said[: camera.start()] + said[camera.end() :]
    shoot = _SHOOT.search(_CALLED_THAT.sub(" ", said)) is not None
    if not disks and (not shoot or re.search(r"\b(?:pull|bring)(?: \w+)? up\b", said, re.I)) or _QUESTION.match(said):
        return None  # "pull up yesterday's video" is no copying
    if m := _DISK_SHOWS.fullmatch(said):
        return [Step("show", to=Place(disk=m["d"]))]
    # One clause each, and the ones that only tell where the files are go
    clauses = []
    for clause in re.split(
        rf"\s*[.!?;]+\s*|\s*,\s*(?={_DISK_VERB}\b)|\s*,?\s+(?=(?:and|so|then|can you|could you|please)\b)",
        said,
        flags=re.I,
    ):
        clause = re.sub(
            r"^(?:(?:and|so|then|now|also|just|please|okay|ok|hey|uh|um|let's|let us|(?:can|could|would|will) you|i (?:want|need|would like) (?:you )?to|i'd like (?:you )?to|help me|go ahead and|have it)[\s,]+)+",
            "",
            clause.strip(" ,"),
            flags=re.I,
        ).strip(" ,")
        if not clause or re.fullmatch(
            r"(?:and|so|then|now|can you|could you|please|okay|ok|hey|uh|um|thanks|thank you|tantis)", clause, re.I
        ):
            continue
        context = (
            _IT_IS_IN.match(clause)
            and not _SHOOT.search(clause)
            and re.search(_DISK, clause, re.I)
            and not re.search(rf"\b(?:{_KINDS_MANY}|everything)\b", clause, re.I)
        )
        if not context and not _ON_THE_WAY.fullmatch(clause):
            clauses.append(clause)
    if not clauses:
        return [Step("show", to=Place(disk=disks[0]))] if disks and _ON_THE_WAY.search(said) else None
    if any(_DISK_WIPE.search(c) for c in clauses):
        return [Step("refuse", name=NEVER_WIPED)] if disks else None
    said = " and ".join(clauses)
    if (
        disks
        and re.search(rf"\b(?:to|into|onto) (?:my |the |this |that |an? )?(?:[\w']+ ){{0,4}}?{_DISK}", said, re.I)
        or _DISK_OTHER.search(
            re.sub(
                rf"\bonly(?= (?:the )?(?:{_KINDS_MANY}|raws?|stills|clips|footage|{_CAMERA_END.pattern.replace('?P<e>', '?:')})\b)",
                "",
                said,
                flags=re.I,
            )
        )
    ):
        return None  # "... to the SD card"
    if not _DISK_COPY.search(said):
        return None
    if not disks and (_NOT_A_FILE.search(said) or _ELSEWHERE.search(said) or _NOT_MOVED.search(said)):
        return None  # "make a note about today's shoot"
    for name in disks:
        said = re.sub(
            rf"\s*(?:\b(?:that(?:'s| is| are)|which (?:is|are)) )?(?:\b(?:from|on|off(?: of)?|out of|in(?:side)?(?: of)?|of) )?(?:\b(?:my|the|this|that|an?) )?(?:inserted )?{re.escape(name)}(?:'s)?",
            " ",
            said,
            count=1,
            flags=re.I,
        )
    if re.search(_DISK, said, re.I):
        return None
    said = " ".join(said.split())
    # "Make a new folder in media, name it Winter Film, and copy ..."
    if (
        (m := re.search(r",? (?:and )?(?:call|name|title) it (?P<n>[^,.]+?)(?=$|[,.]| and )", said, re.I))
        and (f := re.search(rf"\b{_FOLDER}\b", said, re.I))
        and f.end() <= m.start()
    ):
        said = f"{said[: f.end()]} called {m['n']}{said[f.end() : m.start()]}{said[m.end() :]}"
    # "A folder in Downloads for today's shoot"
    said = re.sub(
        rf"({_FOLDER}(?: {_IN} (?:my |the )?[\w ]+?)?) (?:for|with) (?:(?:all )?(?:of )?(?:the )?files (?:from|of) )?((?:today|yesterday|{'|'.join(cards._WEEK)}|the|my|this)(?:'?s)? (?:shoot|footage|filming))\b",
        r"\1 and \2",
        said,
        flags=re.I,
    )
    # "A new folder in Downloads called FS5 test"
    said = re.sub(
        rf"({_FOLDER})( (?:in|on|inside(?: of)?) [^,.]{{1,40}}?) ({_CALLED} [^,.]+?)(?=$|[,.]| and | then )",
        r"\1 \3\2",
        said,
        flags=re.I,
    )
    to, new, name = None, False, ""
    if m := _FRESH_FOLDER.search(f" {said}"):
        new, name, said = True, _name(m["n"] or ""), f"{f' {said}'[: m.start()]} and {f' {said}'[m.end() :]}"
    asked = []
    for part in re.split(r"\s*[,.]+\s*|\s+(?:and then|and|then)\s+", said):
        part = part.strip()
        for m in re.finditer(rf"(?:^|\s+)(?:{_INTO}) ", part, re.I):
            # "In Downloads in the media folder"
            where = re.sub(
                rf"^((?:my |the )?(?:downloads|documents|desktop)(?: {_FOLDER})?) in(?:side)?(?: of)? (.+)",
                r"\2 in \1",
                part[m.end() :],
                flags=re.I,
            )
            if _DAY.match(where) or _SHOOT.match(_strip(where)) or re.match(r"(?:there|it|that|here)\b", where, re.I):
                continue
            place = _place(where, True) or _place(where)
            if place is None or place.there or place.here:
                continue
            if _ELSEWHERE.search(part[m.start() :]):
                return None
            to, part = place, part[: m.start()]
            break
        asked.append(part)
    if to is not None and to.new:
        to, new = None, True
    if (read := _read_day(" ".join(asked))) is None:
        return None
    day, words = read
    if re.search(r"\ban? (?:[\w']+ )?(?:picture|photo|video|clip|movie|recording|pic)\b", words, re.I) or any(
        not _KNOWN.fullmatch(w) for w in re.findall(r"[\w']+", words)
    ):
        return None  # "take a picture of my SD card", "get directions to the shoot"
    newest = re.search(
        rf"\b(?:last|latest|newest|most recent) (?:(?P<n>\d{{1,3}}|{'|'.join(_NUMBERS)}) )?", words, re.I
    )
    kinds = [kind for kind, names in _DISK_KINDS if re.search(rf"\b(?:{names})\b", words, re.I)]
    named = list(dict.fromkeys(f".{m['e'].lower()}" for m in _CAMERA_END.finditer(words)))
    raw = _RAW_PHOTOS.search(words) is not None
    if _WHOLE.search(words):
        kind = "whole"
    elif named or raw:  # "the NEFs and JPEGs", "raw photos and videos"
        kind = " ".join([*(["raw"] if raw else []), *(["video"] if "video" in kinds and not named else []), *named])
    elif not kinds and re.search(r"\braw (?:files?|ones?)\b", words, re.I):
        kind = "raw file"
    elif len(kinds) == 1:
        kind = kinds[0]
    elif set(kinds) == {"video", "picture"}:
        kind = "media"
    elif not kinds and (
        shoot
        or disks
        and re.fullmatch(
            rf"\W*(?:(?:{_MOVES}|copy|import|offload|off-load|unload|dump|back up|grab|get|transfer|all|of|the|my|and|over|off)\W*)+",
            words,
            re.I,
        )
        or re.search(r"\b(?:all|everything|files?|stuff|things?|contents?|them|those|it|what)\b", words, re.I)
    ):
        kind = "item"
    else:
        return None
    if (
        kind != "item"
        and re.search(r"\ball (?:of )?(?:the |my )?files\b", words, re.I)
        and kinds == ["video"]
        and re.search(r"\b(?:photos?|pictures?)\b", words, re.I)
    ):
        kind = "media"
    n = 0
    if newest and not day:
        n = int(newest["n"]) if (newest["n"] or "").isdigit() else _NUMBERS.get((newest["n"] or "one").lower(), 1)
    if not re.search(_DISK, " ".join(disks), re.I) and to is None and not new:
        new = True
    what = What(
        kind=kind,
        every=not n,
        newest=n,
        day=day,
        source=Place(disk=disks[0] if disks else f"shoot {camera['c']}" if camera else "shoot"),
    )
    if to is None:
        to, new = Place(known="Downloads"), True
    return [Step("copy", what=what, to=Place(name=name, new=True, inside=to) if new else to)]


# ------------------------------------------------- when the rules do not read it

_FORM_WORDS = set(
    "folders inside then on with move copy from into new folder called make rename open none all the every everything files file videos video photos photo pictures pdfs sd card drive usb to a an in my of and it them that".split()
)
# A condition the forms have no place for: leaving it out would move too much.
_CONDITION = re.compile(
    r"\b(?:except|unless|but not|not the|only if|if|older|newer|bigger|larger|smaller|longer|shorter|before|after|since|between|than|without|duplicates?|delete|erase|remove|trash|format|compress|zip|convert|email|send|share|upload|print|each|sort|organi[sz]e|by (?:date|type|name|size|kind))\b",
    re.I,
)


# "A Homework folder in each of them", "each one needs a Homework folder": folders again, no condition.
IN_EACH = re.compile(
    r"\b(?:in(?:side)?(?: of)?|within|under|to) (?:each|every|both|all|them|those)\b(?: (?:one|single one|of (?:them|those|these|the \w+)|folder|subfolder))*|\beach (?:one |of (?:them|those|these) |folder )?(?=(?:needs?|has|have|gets?|should|must|with)\b)",
    re.I,
)


def conditions(text: str) -> bool:
    """ "Only if", "older than", "sort by": more than moving and making."""
    return _CONDITION.search(IN_EACH.sub("", text)) is not None


_THE_CARD = re.compile(r"\b(?:the|my|that|this) card\b(?= ?(?:$|[.,!?]|and|to|into|in|from|is|has|please|over))", re.I)


# "The Canon card", "my FS7's memory card"
_CAMERA_CARD = re.compile(rf"\b(?P<c>{cards.CAMERA})(?:'s)?(?: cameras?)?(?:'s)? cards?\b", re.I)
# "From my Nikon", "off the FX3", "on my camera": its card. Not "from the Canon folder", and not "onto my camera".
_FROM_CAMERA = re.compile(
    rf"\b(?P<f>(?:from|off(?: of)?|out of) |(?:that (?:are|is) |that's )?(?:in|on)(?: of)? (?=[^,.]*? (?:to|into|and|in)\b))(?P<a>my|our|the|this|that) (?:(?P<c>{cards.CAMERA})(?: camera)?|camera)(?=$|[,.!?]| (?:and|to|into|in|on|from|then|please|over|that|for)\b)",
    re.I,
)
_CAMERA_SHOT = re.compile(
    rf"\b(?P<c>{cards.CAMERA}) (?=(?:photos?|pictures?|videos?|clips?|footage|shoot|stills|recordings?|files)\b)", re.I
)


def _card_said(text: str) -> str:
    """ "The clips on the card", "the Canon card", "from my Nikon Z8": which card is clear."""
    if not isinstance(text, str):
        return text
    text = re.sub(r"\b(?:st|std|esd) (?=cards?\b)", "SD ", text, flags=re.I)  # heard for it
    text = re.sub(
        rf"\b{cards.CAMERA}", lambda m: re.sub(r"(?<=\w)[-,](?=\w)", "", m[0]), text, flags=re.I
    )  # "X-T5", "A6,700"
    files = re.search(
        rf"\b(?:{_KINDS_MANY}|videos?|clips?|footage|photos?|pictures?|shoot|stills|raws|everything|stuff)\b",
        text,
        re.I,
    ) or _CAMERA_END.search(text)
    if re.search(_DISK, text, re.I):
        return text
    if _CAMERA_CARD.search(text) and (files or re.search(rf"\b(?:{_DISK_VERB}|{_SHOWS}|back up)\b", text, re.I)):
        return _CAMERA_CARD.sub(lambda m: f"{m['c']} SD card", text)
    if not files:
        return text
    if _FROM_CAMERA.search(text):
        return _FROM_CAMERA.sub(lambda m: f"{m['f']}{m['a']} {m['c'] + ' ' if m['c'] else ''}SD card", text, count=1)
    return _THE_CARD.sub("the SD card", text)


# "Yo, pull up the Homework folder", "make College with Thermo inside", "change the title of the essay to ..."
_FOLDER_WORK = re.compile(
    rf"\b(?:{_FOLDER}s?)\b.*\b(?:{_MAKES}|open|pull up|bring up|show|set up|put|needs?|containing|inside|rename|name)\b|\b(?:{_MAKES}|open|pull up|bring up|show|set up|put|rename|name)\b.*\b(?:{_FOLDER}s?)\b",
    re.I | re.S,
)
_NAME_WORK = re.compile(r"\b(?:re-?name|name|title|call)\b", re.I)


def about_files(text: str) -> bool:
    """Words about moving or copying files that no rule read: worth asking what they mean."""
    if isinstance(text, str) and page_about(text):
        return False  # "a website about moving files" (26 December)
    text = _card_said(plainer(text) if isinstance(text, str) else text)
    if isinstance(text, str):
        text = re.sub(r"\bcard (?:\d+|one|two|three|four|five)\b", "Reel", text, flags=re.I)  # a folder "Card 2"
        text = re.sub(r"\b[A-Z][a-z]+ (?:Notes|Slides|Cards)\b", "Reel", text)  # ... "Lecture Notes"
    if (
        isinstance(text, str) and 8 < len(text) <= 300 and "\n" not in text.strip()
        and not conditions(text) and not _elsewhere(text) and not _QUESTION.match(_POLITE.sub("", text.strip()))
        and not _NOT_A_FILE.search(re.sub(_DISK, "", text, flags=re.I))
        and (_FOLDER_WORK.search(text) or _NAME_WORK.search(text) and re.search(_PAPER.pattern.replace(")$|", r")\b|").replace(")$", r")\b"), text, re.I))
    ):  # fmt: skip
        return True
    if (
        not isinstance(text, str)
        or not 8 < len(text) <= 700
        or "\n" in text.strip()
        or conditions(text)
        or _QUESTION.match(_POLITE.sub("", text.strip()))
    ):
        return False
    files_said = re.search(
        rf"\b(?:{_FOLDER}s?|{_KINDS_MANY}|files?|clips?|footage|downloads|desktop|documents|media)\b|{_DISK}",
        text,
        re.I,
    ) or _SHOOT.search(text)
    acts = re.search(
        rf"\b(?:{_MOVES}|mov(?:e|ing)|putting|sticking|copy(?:ing)?|toss|dump|rename|import|transfer|offload|grab|get|take|go(?:es)?|belongs?|should be|needs? to (?:be|go)|has to (?:be|go)|have to (?:be|go)|end up|(?:need|want|like) .+ (?:in|into|to|on|over)|{_MAKES}(?: me)? (?:an? |the )?(?:new )?{_FOLDER})\b",
        text,
        re.I,
    )
    # "Media needs a new folder Archive", "Documents should have Work, split up into ..."
    acts = acts or re.search(rf"\b{_FOLDER}s?\b|\b(?:downloads|desktop|documents|media)\b", text, re.I) and re.search(
        r"\b(?:lives?|sits?|stays?|needs?|should (?:have|be|go|sit|live|just be)|has to|have to|split|divided|wrap|hide|tuck|nest|name|call|under|within|below|(?:love|want|like|use) (?:an?|some)) ", text + " ", re.I
    )  # fmt: skip
    return (
        bool(files_said and acts)
        and not _elsewhere(text)
        and not (
            _NOT_A_FILE.search(re.sub(_DISK, "", text, flags=re.I))
            and not re.search(r"\bfiles?\b|\bfolder\b", text, re.I)
        )
    )


def about_a_card(text: str) -> bool:
    """Copying from a card, and not into an app: never a job for clicks in Finder."""
    text = _card_said(text)
    return (
        isinstance(text, str) and len(text) <= 300 and (re.search(_DISK, text, re.I) is not None or _SHOOT.search(text) is not None and re.search(rf"\b(?:copy|move|transfer|import) [^.]*(?:{_KINDS_MANY}|footage|everything)\b", text, re.I) is not None)
        and re.search(r"\b(?:copy|import|transfer|move|offload|back up|grab|dump|take|put|get)\b", text, re.I) is not None
        and not _QUESTION.match(_POLITE.sub("", text.strip())) and not _ELSEWHERE.search(text)
        and not re.search(r"\b(?:premiere|final cut|davinci|resolve|lightroom|imovie|capcut|after effects|photoshop|eject|buy|price|note|(?:picture|photo|video) of)\b", text, re.I)
    )  # fmt: skip


def _names_of(steps: list[Step]):
    for s in steps:
        if s.do == "refuse":
            continue
        yield s.name
        yield from (n for path in s.paths for n in path)
        if s.what and " and " not in s.what.name:  # "the lab report, the essay and the syllabus"
            yield s.what.name
        for place in (s.to, s.what.source if s.what else None):
            while place is not None:
                yield place.name
                place = place.inside


# "I need to organize my files. Please move ...": why, and then what.
_WHY = re.compile(
    r"^(?:(?:hey|hi|okay|ok|so|uh|um|yo|well|alright)[\s,]+)*(?:i(?:'m| am)? (?:need|want|have|would like|trying|going|gotta|'d like)(?: to)? (?:organi[sz]e|sort(?: out)?|clean up|tidy(?: up)?|find|get|access|see|back up) (?:my |the |some |all )?(?:files?|stuff|things|folders?|something|assignments|footage|clips|project|computer|desktop|mac|it)(?: \w+)?|hey siri)\s*(?:[.,;:]+\s*(?:so |and |then )*|\s+so\s+)(?=\w+ \w+)",
    re.I,
)
# Said for it: "yoink the lab report into Homework"
_SLANG = re.compile(r"\b(?:yoink|chuck|plop|slap|shove|pop|yeet|sling|scoot|shift|toss|slide|drop off)(?= (?:it|them|that|those|the|my|all|every|this|these|everything)\b)", re.I)
_UMS = re.compile(r"(?:^|(?<=[\s,]))(?:uh+|um+|yo|like(?=,)|you know(?=,)|okay so|ok so)[\s,]+|,\s*(?:like|you know|uh+|um+)(?=,|$)", re.I)


# 23 December: a folder "Trip thanks". In "rename it to Thanks" it is the name.
_THANKS = re.compile(r"(?<!\bto)(?<!\bas)(?<!\binto)(?<!\bcalled)(?<!\bnamed)[\s,.!]+(?:thanks|thank you|thx)(?: (?:so|very) much| a lot)?[\s.!]*$", re.I)
# No folder is called that: a sentence was not taken apart.
_TOO_MUCH = re.compile(
    rf"\b(?:{_CALLED}|(?:a|an|new|the) {_FOLDER}|{_FOLDER} (?:in|inside|within|called))\b|^(?:new|this|all|please) \w|\b(?:to|in|into) new\b|,|\. \w|\bplease\b|\b(?:in|from|to) the$"
    rf"|^(?:today|yesterday)\b|^(?:{cards.CARD})$|\b(?:downloads|documents|movies|desktop) to\b|^(?:something|user|word docs?)\b", re.I)  # fmt: skip


def plainer(text: str) -> str:
    """Without the "uh" and the reason why, and with "move" for the slang."""
    text = _UMS.sub("", text).strip(" ,") if _UMS.search(text) else text
    text = _THANKS.sub("", text)
    return _paths_said(_SLANG.sub("move", _WHY.sub("", text)))


_A_CARD = rf"\b(?:{cards.CARD}|xqd|sxs|fs7|cards?|camera)\b"
_SLASHED = re.compile(r"\b(?P<p>into|in|to|under|inside)\s+(?P<path>[A-Z][\w'-]*(?: [\w'-]+){0,3}(?:\s?/\s?[A-Z][\w'-]*(?: (?!in\b|inside\b|on\b|within\b|under\b|from\b|folder\b)[\w'-]+){0,3})+)(?: folders?)?(?=\s+(?:in|inside|on|within|under)\b|\s*[.,!?]|\s*$)")
_LISTED = re.compile(r"^(?:in )?(?P<path>[A-Z][\w'-]*(?: [\w'-]+){0,3}(?:, (?:then )?[A-Z][\w'-]*(?: (?:[A-Z][\w'-]*|\d+)){0,3})+), (?P<do>(?:put|copy|dump|move|throw|stick|drop|import|save)\b.+?)\s+(?:in there|there|in it|into it|in that|into that)\W*$")
# What a shoot's folders are called. Two of these in a row of names say where one name ends and the next begins.
_SHOOT_PART = re.compile(r"\b(?:(?:FS7|FX\d|A7S?)(?: [A-D]\b)?|[A-D][ -]Cam|(?:Card|Day|Reel|Shoot|Scene|Roll) (?:\d+|One|Two|Three|Four)|Main Unit|Second Unit|B-?Roll|Camera Originals|Footage|Raw|Clips|Ingest|Rushes|Selects|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day(?: (?:Night|Morning|Afternoon|Evening))?)\b")
_RUN_TOGETHER = re.compile(r"^(?P<do>(?:copy|import|offload|dump|put|move|transfer|save|get|take)\b.{2,60}?)\s+(?:to|into|onto|on|in)\s+(?:the |my )?(?P<path>(?:(?:desktop|downloads|documents|movies|pictures|media)\b\s*)?[A-Z][^,.:;/]*?)(?:\s+(?:new\s+)?folders?)?\W*$", re.I)


_RUN_FIRST = re.compile(r"^in (?P<path>[A-Z][^,.:;/]*?), (?P<do>(?:put|copy|dump|move|throw|stick|drop|import|save)\b.+?)(?:\s+(?:in there|there|in it|into it))?\W*$", re.I)


def _nested(names: list[str]) -> str:
    return " inside ".join(names[::-1])


def _run_together(path: str) -> list[str]:
    """ "Downloads Kettle Test Card 2 Friday Night" -> Downloads, Kettle Test, Card 2, Friday Night. [] when it is one name for all anybody knows."""
    base = re.match(r"(?i)(?:desktop|downloads|documents|movies|pictures|media)\b\s*", path)
    rest, out, at = path[base.end() :] if base else path, [base[0].strip()] if base else [], 0
    parts = list(_SHOOT_PART.finditer(rest))
    if len(parts) < 2 or re.search(rf"\b(?:{_CALLED}|in|inside|within|under|into|to|from|and|then|(?-i:a)|an|the|{_FOLDER})\b", rest, re.I):
        return []
    for m in parts:
        out += [rest[at : m.start()].strip(), m[0]]
        at = m.end()
    out = [x for x in [*out, rest[at:].strip()] if x]
    return out if all(x[0].isupper() or x[0].isdigit() or i == 0 for i, x in enumerate(out)) else []


def _paths_said(text: str) -> str:
    """Folders in each other that are said as a path: "Footage/FS7 inside Camping Rest", "Camping Rest, Footage, FS7, put it all in there"."""
    if "/" in text and re.search(_A_CARD, text, re.I):  # `_place` reads "to School/Chemistry" itself
        text = _SLASHED.sub(lambda m: f"{m['p']} {_nested([x.strip() for x in m['path'].split('/')])}", text)
    if m := _LISTED.match(text):
        return f"{m['do']} into {_nested([re.sub('^then ', '', x.strip()) for x in m['path'].split(',')])}"
    if (m := _RUN_FIRST.match(text) or _RUN_TOGETHER.match(text)) and re.search(_A_CARD, m["do"], re.I) and (names := _run_together(m["path"])):
        return f"{m['do']} into {_nested(names)}"
    return text


_IN_THIS_WINDOW = re.compile(r"\b(?:open|pull|bring|go|load|show|launch|get|visit)\b.*\bthis window\b", re.I)


_NO_NEW_NAME = re.compile(r"(?:some|any)thing\b|whatever\b|what(?:ever)? |the (?:current|same|right|correct|first|title)\b|(?:the |today's )(?:current )?(?:date|name)\b|(?:a|an|its|their|our) (?:\w+ )*names?\b|match\b|make\b|include\b|requested\b|(?:he|she|they|i|we|you)\b.*\b(?:said|asked|wants?|like)|be (?!\w+$)", re.I)


def file_request(text: str, app: str | None = None, recent: bool = False) -> list[Step] | None:
    if isinstance(text, str):
        if passes_a_page(text, is_browser, app or "") or to_place(text, app) or floats_a_video(text, is_browser):
            return None  # "move the current site from Helium to Firefox", "open Finder and move it to the right half": no files
        in_front, a_folder = (app or "").lower(), re.search(rf"\b(?:{_FOLDER}|finder)\b", text, re.I)
        if (site := site_here(text)) and (in_front != "finder" or not known_name(text)):
            return None  # 22 December: "open Gemini in this window", and "this window" was Safari's
        if not site and not a_folder and in_front not in ("", "finder", "tantis") and _IN_THIS_WINDOW.search(text):
            return None
        if (more := naming.asked(text)) is not None:
            return _added_names(more, (app or "").lower() == "finder")
        text = "show my downloads" if asks_for_downloads(text) else plainer(text)
    steps = _file_request(text, app, recent)
    if steps and any(s.do == "rename" and s.added is None and _NO_NEW_NAME.match(s.name) for s in steps):
        return None  # "rename this to something better"
    if steps is None and isinstance(text, str):
        from . import filejobs

        steps = filejobs.nested_copy(text)
    if steps and any(_TOO_MUCH.search(n) for n in _names_of(steps) if n):
        return None
    from . import filejobs

    if steps and filejobs.leaves_out(text, steps):
        return None
    if steps and len(steps) == 1:
        # Read, but not all of it: "Go to my desktop and create a folder Spring", "today's SxS card videos"
        only = steps[0]
        if only.do == "show" and re.search(rf"\b(?:make|create|copy|move|rename)\b.*\b(?:{_FOLDER}s?|to|into)\b", _POLITE.sub("", text), re.I):
            return None
        if only.do == "copy" and only.what is not None and only.what.source and only.what.source.disk and not only.what.day and filejobs._day_of_clips(text, [n for n in _names_of(steps) if n]):
            return None
    return steps


# "Send a message: move all the PDFs ..." is no moving, and these folders are not Finder's
_A_MESSAGE = re.compile(
    rf"send\b[^:]{{0,60}}:|{_MAKES}(?: me)? (?:an? |another |the )?(?:new )?(?:bookmarks?|favou?rites?|e-?mail|g?mail|smart|shared|playlist|chat) {_FOLDER}\b", re.I
)


def _file_request(text: str, app: str | None = None, recent: bool = False) -> list[Step] | None:
    """What to do with which files, when that is all `text` asks for. `app` is
    the one in front; `recent`: the last thing done was a move, so "it" is that."""
    from . import filejobs, folders

    if not isinstance(text, str) or not 4 < len(text) <= 700 or "\n" in text.strip():
        return None
    if re.search(r"\bviews\b", text, re.I) and re.search(r"\b(?:videos?|vids?)\b", text, re.I):
        return None  # "select the video that has over 500,000 views": on YouTube
    said = " ".join(text.replace("\u2019", "'").split())
    said = re.sub(r"\b(can|could|will|would) u\b", r"\1 you", said, flags=re.I)
    said = _ASKS_RENAME.sub("rename ", said)
    if re.match(r"rename\b", said):
        said = re.sub(r"(?<=\w)[\s,]+(?:like|uh|um|you know),\s*", " ", said, flags=re.I)
    said = _PLEASE_SUFFIX.sub("", _POLITE.sub("", said).rstrip(" .,!?")).strip(" .,!?")
    said = re.sub(
        r"^(?:(?:(?:can|could|would|will) you|i (?:want|need) (?:you )?to|i'd like (?:you )?to|okay|ok|hey|hi|alright|now|just|so|uh|um|please|let's)[\s,]+)+(?=\S)",
        "",
        said,
        flags=re.I,
    )
    said = re.sub(r"^(?:in|using|on) (?:the )?finder[\s,]+|\b(?:uh|um)[\s,]+", "", said, flags=re.I)
    said = re.sub(r"^(?:(?:please|now|just|also|actually|wait|sorry|no)[\s,]+)+", "", said, flags=re.I)
    if _A_MESSAGE.match(said):
        return None
    said = re.sub(rf"\s+dot\s+({'|'.join(_EXTENSIONS)})\b", r".\1", said, flags=re.I)  # "resume dot pdf"
    said = re.sub(r"\s+instead$", "", said, flags=re.I)
    said = re.sub(r"\b(there|it|them|folder|desktop|documents|downloads),? (?:too|as well|also)$", r"\1", said, flags=re.I)
    said = re.sub(
        rf"\b({_FOLDER}s?) call (?!it\b|that\b|them\b|this\b)(?=\w)", r"\1 called ", said, flags=re.I
    )  # heard for "called"
    if (both := filejobs.tree_and_files(said, app)) is not None:
        return both
    on_card = " ".join(_card_said(text).replace("\u2019", "'").split())
    on_card = re.sub(rf"\b({_FOLDER}s?) call (?!it\b|that\b|them\b|this\b)(?=\w)", r"\1 called ", on_card, flags=re.I)
    other = None
    if not re.search(_DISK, on_card, re.I) and (named := folders.shoot_folder(said)) is not None:
        said, sure = named
        if not sure and (other := card_request(on_card)) is not None and (len(other) != 1 or other[0].do != "copy"):
            other = None
    elif (
        (chain := folders.chained(_PLEASE_SUFFIX.sub("", on_card))) is not None
        and (steps := card_request(f"{chain[0]} to Downloads")) is not None
        and len(steps) == 1
        and steps[0].do == "copy"
    ):
        return [replace(steps[0], to=folders.in_place(chain[1], Place(known="Downloads")))]
    elif (steps := card_request(on_card)) is not None:
        return steps
    if (steps := _on_this_mac(said, app, recent)) is not None and other is not None:
        steps = [replace(steps[0], other=other[0])] if len(steps) == 1 else None
    if steps and any(
        s.what and re.search(_DISK, s.what.name, re.I) for s in steps
    ):  # "the clips on my SD card belong in Media"
        return card_request(folders.plain(on_card))
    return steps or other


def _added_names(more: naming.Added, finder: bool) -> list[Step] | None:
    """ "Rename these three PDFs to have December 22 at the end"."""
    what = _what(more.what) if more.what else What(selected=True)
    if what is None or what.before:
        what = What(selected=True)
    if more.count > 1 and what.name and not (what.every or what.count):
        what = replace(what, count=more.count, said=f"{more.count} {what.name}")
    if not finder and (what.selected or _NOT_A_FILE.search(more.what) or not (what.kind or what.source or _PAPER.search(more.what))):
        return None  # "these", with another app in front
    return [Step("rename", what=what, name=more.words, added=more)]


def _on_this_mac(said: str, app: str | None, recent: bool) -> list[Step] | None:
    from . import folders

    said = folders.plain(re.sub(_A_COPY_OF, "copy ", said, count=1, flags=re.I))
    # "Take the lab report and put it on my desktop"
    said = re.sub(
        r"^(?:take|get|grab) (.+?)(?:\s*[,.]\s*(?:and )?(?:then )?| and (?:then )?)(put|move|place|drop|stick|throw|drag) (?:it|them) (?:(in(?:to|side(?: of)?)? )|(on|to) )?(?=\w)",
        lambda m: f"{m[2]} {m[1]} {'into ' if m[3] else 'to ' if m[4] else ''}",
        said,
        count=1,
        flags=re.I,
    )
    said = _CORRECTED.sub(r"\1 ", said)
    said, opened = re.subn(
        r"^(?:(?:so|okay|ok|hey)[\s,]+)?(?:i have|i've got|i got|i'm in|i'm on|i am in|i am on) (?:the |my )?finder(?: app| window)?(?: (?:open(?:ed)?|up|right now|now|already))*[\s.,!]+(?=\w)", "", said, flags=re.I
    )  # fmt: skip
    if opened:
        said = re.sub(
            r"^(?:(?:(?:can|could|would|will) you|so|please|and|now|just|i (?:want|need) you to)[\s,]+)+",
            "",
            said,
            flags=re.I,
        )
    said = _GATHER_BARE.sub(_gathered, _GATHER.sub(_gathered, said))
    finder = bool(opened) or (app or "").lower() == "finder"
    said = _as_rename(said, finder)
    if _BACK.fullmatch(said):
        return [Step("undo")]
    if len(re.findall(rf"\b(?:{_IN}|{_INTO})\b", said, re.I)) > 24:
        return None
    steps: list[Step] = []
    maker = folders.Maker()
    if (
        (chain := folders.chained(said)) is not None
        and re.match(rf"(?:{_MOVES}|{_COPIES}|take|get|grab) ", chain[0], re.I)
        and not _elsewhere(said)
        and not re.search(r"\b(?:except|unless|but not|other than|besides|apart from)\b", said, re.I)
    ):
        words = re.sub(rf"^(?:{_MOVES}|{_COPIES}|take|get|grab) ", "", chain[0], flags=re.I)
        do = "copy" if re.match(_COPIES, chain[0], re.I) else "move"
        step = _step(f"{do} {words} into a new folder", finder, app or "", not recent)
        if step is not None and step.do == do and step.what.name.lower() != words.lower():
            return [replace(step, to=chain[1])]
    if re.search(r"\b(?:except|unless|but not|other than|besides|apart from)\b", said, re.I):
        return None  # leaving that out would move too much
    if several := _rename_several(said, finder):
        return several
    for part in _SPLIT.split(said):
        points_back = rf"\b(?:it|them)\b|^(?:{_MOVES}|{_COPIES}|{_MAKES}|open)\b.*\b(?:there|that(?: new)? {_FOLDER})$"
        first = not steps and not (recent and re.search(points_back, part.strip(" ,.!?"), re.I))
        part = _by_name(part, steps)
        if m := _A_COPY.fullmatch(part.strip(" ,.!?")):  # "make a copy of the notes": no folder is made, and the app Notes is not meant
            part = f"{'copy' if m['to'] else 'duplicate'} {m['w']}{m['to'] or ''}"
        maker.follows = bool(steps) or recent
        if re.match(rf"{_MAKES}\b", part, re.I) and _elsewhere(re.sub(r"\b(?:empty|blank) ", "", part, flags=re.I)):
            return None
        try:
            goes_on = maker.open
            if (made := maker.read(part.strip(" ,.!?"))) is not None:
                if (
                    goes_on
                    and len(made.paths) > 1
                    and steps[-1].do == "create"
                    and steps[-1].name == made.name
                    and steps[-1].to == made.to
                ):
                    steps[-1] = made
                elif (
                    made.to is None
                    and not steps
                    and not (finder or made.name)
                    or not steps
                    and _OWN_FOLDERS.search(app or "")
                    and made.to is None
                ):
                    return None
                else:
                    steps.append(made)
                continue
        except folders.Bad:
            return None
        part = re.sub(r"\bit first\b", "it", part)
        if steps:
            part = _the_one_before(part, steps[-1])
        step = _trash_step(part, finder or bool(steps))
        if step is not None:
            if step.what.before and first:
                step = replace(step, what=What(selected=True))
            elif step.what.name and _NO_NAME.fullmatch(step.what.name) and not _A_SHOOT.fullmatch(step.what.name):
                return None
        elif not _elsewhere(part):
            step = _step(part, finder or bool(steps), app or "", first)
        if step is None:
            return None
        if step.do == "show" and step.to and step.to.here and not steps and len(_SPLIT.split(said)) > 1:
            steps.append(step)  # "open Finder and ..."
            continue
        steps.append(step)
    if len(steps) > 1 and steps[0].do == "show" and steps[0].to == Place(here=True):
        steps = steps[1:]
    elif len(steps) == 1 and steps[0].do == "show" and steps[0].to == Place(here=True):
        return None  # "open Finder" is an app
    return folders.joined(steps) if 0 < len(steps) <= 8 else None


# ------------------------------------------------------------- what is on disk

_NUMBER_WORDS = {
    w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())
}
# Programs' own folders: CacheClip holds copies of whole paths, "Downloads/Media" too.
_SKIP_DIRS = {
    "node_modules",
    "__pycache__",
    "venv",
    "site-packages",
    "build",
    "DerivedData",
    "CacheClip",
    "ProxyMedia",
    "Resolve Project Backups",
    "tmp",
    "temp",
    "cache",
    "Caches",
}
_PACKAGE = re.compile(
    r"\.(?:app|photoslibrary|photolibrary|musiclibrary|tvlibrary|bundle|framework|xcodeproj|playground|pages|numbers|key|rtfd|fcpbundle|imovielibrary|band|logicx|sparsebundle|aplibrary|lrdata|lrlibrary|cocatalog|theater|download|xcworkspace|xcarchive|workflow|dsym|m?pkg|plugin|kext|prefpane|dvdmedia)$",
    re.I,
)


# "What files are in my Downloads folder?": read from the folder (29 December: read off the screen, 13 s, with names that the model got wrong).
_ALL_OF_IT = r"(?:(?:(?:all|some|any)(?:\s+of)?\s+)?(?:the\s+|my\s+|different\s+|specific\s+)*(?:(?:file|folder|document|item)\s+names?|names\s+of\s+(?:the\s+|all\s+(?:the\s+)?)?files|files?(?:\s+(?:and|or)\s+folders?)?|folders?|things?|stuff|items?|documents?|docs|contents|everything|anything|kinds?\s+of\s+(?:files|stuff|things)))"
_THERE_IS = r"(?:(?:that\s+|which\s+)?(?:is|are|was|were|do\s+i\s+(?:currently\s+)?(?:have|keep)|i\s+(?:currently\s+)?(?:have|got|keep|saved|put)|i've\s+(?:got|saved|put)|have\s+i\s+(?:got|saved|put)|am\s+i\s+keeping|there(?:'s|\s+is|\s+are)?|saved|stored|sitting|located|living|kept|found|present|currently|all|right\s+now|exactly|actually|being)\s+)*"
_WITHIN_IT = r"(?:in|inside(?:\s+of)?|within|on|under)"
_LISTS = [
    re.compile(rf"(?:what|which)(?:'s|\s+is|\s+are)?\s+(?:the\s+)?(?:up\s+)?(?:{_ALL_OF_IT}\s+)?{_THERE_IS}{_WITHIN_IT}\s+(?P<where>.+)", re.I),
    re.compile(rf"(?:(?:list|name|read|count)(?:\s+(?:me|out|off))*\s+|a\s+list\s+of\s+)?(?:(?:are|is)\s+there\s+)?(?:{_ALL_OF_IT}|what(?:'s|\s+is|\s+files\s+are))\s+{_THERE_IS}(?:{_WITHIN_IT}|of)\s+(?P<where>.+)", re.I),
    re.compile(rf"(?:how\s+many|(?:the\s+)?(?:total\s+)?(?:number|amount|count)\s+of|count(?:\s+up)?(?:\s+(?:all\s+)?(?:the|my))?|(?:is|are)\s+there\s+(?:a\s+lot\s+of|many|lots\s+of))\s+(?:total\s+|different\s+|the\s+|individual\s+|separate\s+)*(?P<count>{_KINDS_MANY}|things|items|files|folders|documents)\s+{_THERE_IS}{_WITHIN_IT}\s+(?P<where>.+)", re.I),
    re.compile(rf"(?:what(?:'s|\s+is)\s+)?the\s+(?:total\s+)?(?P<count>file|pdf|screenshot|folder|item)\s+count\s+(?:{_WITHIN_IT}|for|of)\s+(?P<where>.+)", re.I),
    re.compile(rf"(?:the\s+|my\s+)?total\s+(?P<count>{_KINDS_MANY}|things|items|files|folders|documents)\s+{_WITHIN_IT}\s+(?P<where>.+)", re.I),
    re.compile(r"(?:count\s+)?(?:the\s+|my\s+)?(?P<where>desktop|downloads?|documents?|pictures)(?:\s+folder)?(?:'s)?\s+(?:(?P<count>file|pdf|screenshot|folder|item)s?\s+)?count", re.I),
    re.compile(rf"count\s+(?:all\s+)?(?:the\s+|my\s+)?(?P<where>desktop|downloads?|documents?|pictures)(?:\s+folder)?(?:'s)?\s+(?P<count>{_KINDS_MANY}|things|items|files|folders|documents)", re.I),
    re.compile(
        rf"(?:(?:what|which)(?:'s|\s+is|\s+was)?\s+(?:is\s+|was\s+)?)?(?:the\s+|my\s+|that\s+)?(?:name\s+of\s+the\s+)?(?:very\s+)?(?:newest|latest|last|most\s+recent(?:ly\s+(?:added|downloaded))?)\s+(?P<new>{_KIND}|thing|item|download|addition)"
        rf"(?:\s+(?:that\s+)?(?:i\s+|was\s+|got\s+|is\s+)?(?:just\s+)?(?P<got>downloaded|saved|added|got|have)?)?(?:\s+(?:that\s+)?(?:is\s+)?(?:in|on|to|from)\s+(?P<where>.+))?",
        re.I,
    ),
    re.compile(r"what\s+(?:did\s+i\s+(?:just\s+)?(?P<got>download)(?:\s+(?P<new>last|most\s+recently|just\s+now))?|have\s+i\s+just\s+(?P<got2>downloaded))", re.I),
    re.compile(rf"(?:which|what)\s+(?P<new>{_KIND}|thing|item)\s+(?:was|is|got|did\s+i)\s+(?:(?:the\s+)?(?:newest|latest|last|most\s+recent)(?:\s+(?:one\s+)?(?:in|on)\s+(?P<where>.+))?|(?P<got>download(?:ed)?|added|saved)(?:\s+(?:in|on|to|from)\s+(?P<where2>.+?))?\s+(?:last|most\s+recently|latest))", re.I),
    re.compile(r"what\s+was\s+(?P<got>downloaded)\s+(?:last|most\s+recently|latest)", re.I),
]


def listing(text: str) -> tuple[Place, str, str] | None:
    """(the folder, "list", "count" or "new", the kind of file) of a question about what a folder holds."""
    said = at_once.core(re.sub(r"\bwhats\b", "what's", re.sub(r"[\s?.!]+$", "", " ".join(text.replace("\u2019", "'").split())), flags=re.I))
    said = re.sub(r"^(?:check|look\s+(?:in|at|through)|go\s+through)\s+((?:my|the)\s+[\w ]+?)\s+and\s+(?:tell|let)\s+me\s+(?:know\s+)?what(?:'s|\s+is)\s+(?:in\s+)?(?:there|it|inside)$", r"what's in \1", said, flags=re.I)
    said = re.sub(r"^(?:check|scan|search)\s+((?:my|the)\s+[\w ]+?)\s+for\s+(the\s+(?:newest|latest|last|most\s+recent)\s+\w+)$", r"\2 in \1", said, flags=re.I)
    if len(said) > 160 or re.search(r"\b(?:show|display|open|pull\s+up|go\s+to|find\s+me)\b", text, re.I):
        return None  # to be seen: in Finder
    turned = re.sub(r"[\s,]+(?:there|then)$", "", said, flags=re.I) if re.search(r"\bdownload", said, re.I) else said
    turned = re.sub(r"^((?:what|which)(?:\s+file)?)\s+(.+?)\s+(is|are|was)$", r"\1 \3 \2", turned, flags=re.I)  # "what the newest file in Downloads is"
    for rx in _LISTS:
        if m := rx.fullmatch(turned) or rx.fullmatch(said):
            g = m.groupdict()
            g["where"] = g.get("where") or g.get("where2")
            if not g.get("where") and not (g.get("got") or g.get("got2") or g.get("new") == "download"):
                return None  # "the latest file": where?
            where = Place(known="Downloads") if not g.get("where") else _place(g["where"], sure=True)
            if where is None or where.new or where.there or re.search(r"\b(?:and|then)\b", g.get("where") or "", re.I) and not where.name:
                continue
            kind = _kind(g.get("new") or g.get("count") or "") or ""
            return where, "new" if g.get("new") or g.get("got") or g.get("got2") else "count" if g.get("count") or said.lower().endswith(" count") else "list", "" if g.get("got2") or g.get("new") in ("last", "download") else kind
    return None


def _key(name: str) -> str:
    """The same for two names that a Mac's disk takes for one: capitals, and an é written in two ways."""
    return unicodedata.normalize("NFC", name).lower()


def words_of(name: str) -> list[str]:
    """ "Calc_3 (final)", "calc three final" -> calc 3 final. Without accents:
    "resume" is said for "Résumé", and many names have the accent as a letter of its own."""
    name = unicodedata.normalize("NFC", re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFD", name)))
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", " ", name)
    return [_NUMBER_WORDS.get(w, w) for w in re.findall(r"[^\W_]+", name.lower())]


# Names that differ only in one of these are different things: "Homework 3" and "Homework 4", "Section A" and "Section B".
_TELLS_APART = re.compile(rf"\d+|[ivx]+|[a-ru-z]|{'|'.join((*_MONTHS, *cards._WEEK))}")


def likeness(said: str, name: str, folder: bool) -> int:
    """How well a file's name is what was said: 4 the same, 1 only nearly, 0 no."""
    if _key(said) == _key(name):
        return 5
    stem = name if folder else os.path.splitext(name)[0]
    want, full, short = words_of(said), words_of(name), words_of(stem)
    if not want:
        return 0
    if want in (full, short) or "".join(want) in ("".join(full), "".join(short)):
        return 4
    n = len(want)
    if any(full[i : i + n] == want for i in range(len(full) - n + 1)):
        return 3
    a, b = "".join(want), "".join(short)
    if len(a) > 4:  # heard as "SPSS TJLBTS": SPSS TJL BTS 2.png
        for i in range(len(full)):
            joined = ""
            for word in full[i:]:
                joined += word
                if joined == a:
                    return 3
                if len(joined) >= len(a):
                    break
    if n > 1 and all(w in full for w in want):
        return 2
    if any(_TELLS_APART.fullmatch(w) and w not in full for w in want):
        return 0  # 23 December: "homework 5" moved Homework 4
    return 1 if len(a) > 3 and len(b) > 3 and SequenceMatcher(None, a, b).ratio() >= 0.84 else 0


def _ending(path: Path) -> str:
    """ ".pdf", ".tar.gz"; none in "Dr. Smith notes" and "Report v1.2"."""
    m = re.search(r"(?:\.tar)?\.(?:[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*|\d{3})$", path.name)
    return m[0] if m and m.start() and not _is_folder(path) else ""


_UNFINISHED = re.compile(r"\.(?:crdownload|download|part|partial|opdownload)$", re.I)
# What a Mac or a camera calls every file: no name for a folder.
_CAMERA_NAME = re.compile(
    r"(?:screen ?shot|screen recording|img|image|dsc|dscf|mvi|photo|untitled|clip)(?:[\W\d_]|at\b)*", re.I
)


def _is_folder(path: Path) -> bool:
    return path.is_dir() and not _PACKAGE.search(path.name)


def _quoted(path: Path) -> str:
    return f"\u201c{path.name}\u201d"


def _count(paths: list[Path]) -> str:
    if len(paths) == 1:
        return _quoted(paths[0])
    folders = sum(_is_folder(p) for p in paths)
    kinds = [f"{n} {w}{'s' if n > 1 else ''}" for n, w in ((len(paths) - folders, "file"), (folders, "folder")) if n]
    return " and ".join(kinds)


def _ends(moves: list[tuple[Path, Path]]) -> list[Path]:
    """Where things are in the end: a file that was moved and then renamed is one file."""
    return list(dict.fromkeys(new for i, (_, new) in enumerate(moves) if all(new != old for old, _ in moves[i + 1 :])))


def _outermost(paths: list[Path]) -> list[Path]:
    """Without what is in a folder that is one of them too, and goes along with it."""
    every = set(paths)
    return [p for p in dict.fromkeys(paths) if every.isdisjoint(p.parents)]


def _called(folder: Path) -> str:
    """ "Media in To Run Free": there is more than one Media."""
    if folder.name == "com~apple~CloudDocs":
        return "iCloud Drive"
    many = folder.name.lower() in ("media", "footage", "clips", "videos", "photos", "audio", "exports", "renders")
    return (
        f"{folder.name} in {folder.parent.name}" if many and folder.parent.name not in _PLACES.values() else folder.name
    )


def _in_the_way(path: Path) -> bool:
    """Something has this name; also a file that is only in iCloud, which is ".essay.pdf.icloud" here."""
    return os.path.lexists(path) or os.path.lexists(path.with_name(f".{path.name}.icloud"))


def _same_file(old: Path, new: Path) -> bool:
    """ "essay" renamed to "Essay": macOS finds the old one under the new name."""
    return (
        old.parent == new.parent
        and old.name.lower() == new.name.lower()
        and os.path.lexists(new)
        and os.path.samefile(old, new)
    )


def move_one(source: Path, target: Path) -> None:
    """Rename that never replaces: macOS checks and moves in one step."""
    if _same_file(source, target):
        os.rename(source, target)
        return
    if sys.platform == "darwin":
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.renamex_np(os.fsencode(source), os.fsencode(target), 0x4) == 0:  # RENAME_EXCL
            return
        code = ctypes.get_errno()
        if code != errno.ENOTSUP:
            raise OSError(code, os.strerror(code), str(target))
    if os.path.lexists(target):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))
    os.rename(source, target)


def clone_one(source: Path, target: Path) -> None:
    """A copy on the same disk, of a file or a whole folder. It never replaces, and is there whole or not at all."""
    code = errno.ENOTSUP
    if sys.platform == "darwin":
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.clonefile(os.fsencode(source), os.fsencode(target), 0x1) == 0:  # CLONE_NOFOLLOW: a link stays a link
            return
        code = ctypes.get_errno()
    if code not in (errno.ENOTSUP, errno.EXDEV):
        raise OSError(code, os.strerror(code), str(target))
    if os.path.lexists(target):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))
    part = target.with_name(f".{os.getpid()}-{time.monotonic_ns()}.tantis-part")
    try:
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, part, symlinks=True)
        else:
            shutil.copy2(source, part, follow_symlinks=False)
        move_one(part, target)
    finally:
        if part.is_dir() and not part.is_symlink():
            shutil.rmtree(part, ignore_errors=True)
        else:
            part.unlink(missing_ok=True)


def _date_added(path: Path) -> float:
    """When it came into its folder, as Finder's "Date Added"; 0 when macOS does not say."""
    if sys.platform != "darwin":
        return 0
    asks = struct.pack("=HHIIIII", 5, 0, 0x10000000, 0, 0, 0, 0)  # ATTR_CMN_ADDEDTIME
    got = ctypes.create_string_buffer(32)
    if ctypes.CDLL(None).getattrlist(os.fsencode(path), asks, got, len(got), 1):  # FSOPT_NOFOLLOW
        return 0
    size, seconds, parts = struct.unpack_from("=Iqq", got.raw)
    return seconds + parts / 1e9 if size >= 20 else 0


def trash_one(path: Path) -> Path:
    """Into the Trash, as Finder does it. Returns where it is there."""
    from Foundation import NSURL, NSFileManager

    url = NSURL.fileURLWithPath_(str(path))
    ok, now, error = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(url, None, None)
    if not ok:
        raise FilesError(
            f"{_quoted(path)} was not deleted: {error.localizedDescription() if error else 'macOS did not allow it'}"
        )
    return Path(now.path()) if now is not None else path


def in_trash(path: Path) -> bool:
    return ".Trash" in path.parts or ".Trashes" in path.parts


_FRONT = 'tell application "Finder" to get POSIX path of (insertion location as alias)'
_SELECTION = """tell application "Finder"
set out to ""
repeat with one in (get selection)
set out to out & POSIX path of (one as alias) & linefeed
end repeat
return out
end tell"""


def ask_finder(script: str) -> list[Path]:
    """The folder Finder shows, or what is selected there. macOS asks once whether Tantis may."""
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        raise FilesError("Finder did not answer. Try again, or say the folder\u2019s name.") from None
    if done.returncode:
        if "-1743" in done.stderr or "not allowed" in done.stderr.lower():
            raise FilesError(
                "macOS does not let Tantis ask Finder. Allow it in System Settings > Privacy & Security > Automation, or say the name."
            )
        raise FilesError("Finder shows no folder that Tantis can use. Say the folder\u2019s name.")
    return [Path(line) for line in done.stdout.splitlines() if line.strip()]


_SELECT = """on run paths
set chosen to {}
repeat with one in paths
set end of chosen to (POSIX file one) as alias
end repeat
tell application "Finder" to reveal chosen
end run"""


def show_in_finder(paths: list[Path], forward: bool = True, opens: bool = False) -> None:
    """A folder is opened, a file is shown selected in its folder, and so are several."""
    if sys.platform != "darwin" or not paths:
        return
    try:
        _show_in_finder(paths, forward, opens)
    except subprocess.TimeoutExpired:  # the files are where they belong; only Finder does not answer
        raise FilesError("Finder did not answer, so I could not show it there.") from None


def _show_in_finder(paths: list[Path], forward: bool, opens: bool) -> None:
    if len(paths) > 1:
        done = subprocess.run(
            ["/usr/bin/osascript", "-e", _SELECT, *map(str, paths[:500])], capture_output=True, text=True, timeout=45
        )
        if done.returncode:
            raise FilesError(
                "Finder did not let Tantis select them. Allow it in System Settings > Privacy & Security > Automation."
            )
        if forward:
            subprocess.run(["/usr/bin/open", "-a", "Finder"], capture_output=True, timeout=20)
        return
    path = paths[0]
    args = ["/usr/bin/open"] + ([] if forward else ["-g"])
    if opens:
        args.append(str(path))
    elif _is_folder(path):
        args += ["-a", "Finder", str(path)]
    else:
        args += ["-R", str(path)]
    with_errors = subprocess.run(args, capture_output=True, timeout=20)
    if with_errors.returncode:
        raise FilesError(f"Finder could not show {_quoted(path)}.")


# Opened with their own app when asked. Anything that can run is only shown.
_OPENS = {e for k in ("pdf", "picture", "video", "song", "document", "spreadsheet", "presentation") for e in _KINDS[k]}


@dataclass
class Action:
    """A step that was looked up and not carried out yet."""

    step: Step
    moves: list[tuple[Path, Path]] = field(default_factory=list)
    copies: list[tuple[Path, Path]] = field(default_factory=list)
    clones: list[tuple[Path, Path]] = field(default_factory=list)  # copies on this Mac
    trash: list[Path] = field(default_factory=list)
    create: Path | None = None
    above: list[Path] = field(default_factory=list)  # new folders that `create` goes in, the outer one first
    below: list[Path] = field(default_factory=list)  # ... and those in it
    blank: list[Path] = field(default_factory=list)  # empty files
    it: Path | None = None  # what "it" is in the next step
    show: list[Path] = field(default_factory=list)
    opens: bool = False
    up: bool = False
    words: str = ""  # what it did
    question: str = ""  # asked first when several files move
    always_ask: bool = False  # ... also with "Ask before sending..." off
    undoes: bool = False


@dataclass
class Done:
    """What can be undone."""

    at: float
    moves: list[tuple[Path, Path]]
    created: list[Path]
    copied: list[Path] = field(default_factory=list)  # from a card or drive
    cloned: list[Path] = field(default_factory=list)  # on this Mac
    # What "it", "there" and "them" are in the next request
    items: list[Path] = field(default_factory=list)
    folder: Path | None = None
    that: Path | None = None

    @property
    def deleted(self) -> bool:
        return any(in_trash(new) for _, new in self.moves)


class Files:
    """Looks up and carries out the steps of one request."""

    def __init__(self, home: Path | None = None, finder=None, last: Done | None = None):
        self.home = Path(home or HOME or Path.home()).resolve()
        self.finder = finder or ask_finder
        self.last = last  # the request before, for "put it back"
        self.that: Path | None = None  # "that folder": the one just made or moved
        self.folder: Path | None = None  # what the step before was about: "there", "in it"
        self.items: list[Path] = [p for p in last.items if os.path.lexists(p)] if last else []  # "it", "them"
        self.moved: list[tuple[Path, Path]] = []
        self.created: list[Path] = []
        self.copied: list[Path] = []
        self.cloned: list[Path] = []
        self.progress = lambda done, of: None
        self.target: Path | None = None  # where a copy goes
        self.into = ""  # the same in words
        self.stop = threading.Event()
        self.finished = False  # one step at least
        self._front: Path | None = None
        self._beside: Path | None = None  # where the files to move are: a folder next to them comes first
        self._moving: set[Path] = set()  # these cannot be where they go

    # ------------------------------------------------------------- folders

    def allowed(self, path: Path) -> bool:
        """Inside the home folder, nothing hidden, not in ~/Library or an app."""
        cloud = self.home / "Library/Mobile Documents/com~apple~CloudDocs"
        try:
            real = path.parent.resolve() / path.name if path != self.home else path
            if real == cloud or cloud in real.parents:
                parts = real.relative_to(cloud).parts
            else:
                parts = real.relative_to(self.home).parts
                if parts and parts[0] in ("Library", "Applications"):
                    return False
        except (ValueError, OSError):
            return False
        return not any(p.startswith(".") for p in parts) and not any(_PACKAGE.search(p) for p in parts[:-1])

    def entries(self, folder: Path) -> list[Path]:
        return [path for path, _, _ in self.scan(folder)]

    def scan(self, folder: Path) -> list[tuple[Path, bool, bool]]:
        """(path, is a folder, is a link) of what is in it, as the listing says: asking for each takes seconds."""
        try:
            with os.scandir(folder) as found:
                seen = [
                    (Path(e.path), e.is_dir() and not _PACKAGE.search(e.name), e.is_symlink())
                    for e in found if not e.name.startswith(".") and e.name != "Icon\r"
                ]  # fmt: skip
                return sorted(seen, key=lambda s: s[0].name.lower())
        except PermissionError:
            raise FilesError(
                f"macOS does not let Tantis into {folder.name or folder}. Allow it in System Settings > Privacy & Security > Files and Folders."
            ) from None
        except OSError as exc:
            raise FilesError(f"{folder.name} could not be read: {exc.strerror or exc}.") from None

    def front(self) -> Path:
        """The folder Finder shows; the Desktop when no window is open."""
        if self._front is None:
            found = self.finder(_FRONT)
            if not found:
                raise FilesError("Finder shows no folder. Say the folder\u2019s name.")
            self._front = found[0]
        return self._front

    def roots(self) -> list[Path]:
        cloud = self.home / "Library/Mobile Documents/com~apple~CloudDocs"
        return [
            p
            for p in (self.home / "Desktop", self.home / "Documents", self.home / "Downloads", cloud, self.home)
            if p.is_dir()
        ]

    def search(
        self, name: str, folders: bool | None, inside: Path | None = None, kind: str = "", every: bool = False
    ) -> list[Path]:
        """What is most like `name`, below `inside` or wherever files usually
        are. Level by level from the top, so the highest one is found first and
        what is hidden away in some project only when nothing else fits.
        `folders`: only those, or only files."""
        best: list[tuple[int, int, Path]] = []
        until, left, seen = time.monotonic() + SEARCH_S, SEARCH_ENTRIES, set()
        level, depth = ([inside] if inside else self.roots()), 1
        while level and depth <= SEARCH_DEPTH:
            below = []
            for folder in level:
                if folder in seen or left <= 0 or time.monotonic() > until or self.stop.is_set():
                    continue
                seen.add(folder)
                try:
                    found = self.scan(folder)
                except FilesError:
                    if folder == inside:
                        raise
                    continue
                left -= len(found)
                for path, is_folder, is_link in found:
                    if folder == self.home and path.name in ("Library", "Applications"):
                        continue
                    if (
                        (folders is None or folders == is_folder)
                        and (like := likeness(name, path.name, is_folder))
                        and self.of_kind(path, kind)
                    ):
                        best.append((like, depth, path))
                    if is_folder and path.name not in _SKIP_DIRS and not is_link:
                        below.append(path)
            if not every and any(b[0] >= 4 for b in best):
                break
            level, depth = below, depth + 1
        if not best:
            return []
        if every:
            return list(dict.fromkeys(p for like, _, p in best if like >= 2))
        top = max(b[0] for b in best)
        best = [b for b in best if b[0] == top]
        near = min(b[1] for b in best)
        return list(dict.fromkeys(p for _, depth, p in best if depth == near or top < 4))

    def one(self, name: str, found: list[Path], moves: bool = True) -> Path:
        if not found:
            raise FilesError(f"I found nothing called \u201c{name}\u201d.")
        if len(found) > 1 and moves:
            some = ", ".join(f"{_quoted(p)} in {p.parent.name}" for p in found[:3])
            raise FilesError(
                f"{len(found)} things fit \u201c{name}\u201d: {some}{' ...' if len(found) > 3 else ''}. Say the whole name, or which folder."
            )
        return found[0]

    def place(self, place: Place | None, moves: bool = True) -> Path:
        if place is not None and place.disk:
            try:
                return cards.choose(cards.disks(), place.disk).path
            except cards.CardError as exc:
                raise FilesError(str(exc)) from None
        if place is None:
            return self.folder or self.front()
        if place.there:
            return (self.that if place.it else None) or self.folder or self.before(place.it) or self.front()
        if place.here:
            return self.front()
        if place.known is not None:
            path = (
                self.home / "Library/Mobile Documents/com~apple~CloudDocs"
                if place.known == "icloud"
                else self.home / place.known
            )
            if not path.is_dir():
                raise FilesError(f"There is no {_called(path)} folder here.")
            return path
        inside = self.place(place.inside, moves) if place.inside else None
        if place.new:
            raise FilesError("Say which folder you mean.")
        return self.named(place, inside, moves)

    def before(self, it: bool) -> Path | None:
        """ "Move the essay into it", after a request that made a folder (23 December: it went to the folder Finder showed)."""
        if self.last is None or time.monotonic() - self.last.at > UNDO_S:
            return None
        folder = self.last.that if it and self.last.that else self.last.folder
        if folder is not None and not folder.is_dir():
            raise FilesError(f"{_quoted(folder)} is not there any more.")
        return folder

    def named(self, place: Place, inside: Path | None, moves: bool = True) -> Path:
        found = [p for p in self.search(place.name, True, inside) if p not in self._moving]
        if found and likeness(place.name, found[0].name, True) >= 4:
            # The highest one. Of two as high, the one near the files, else the first in Finder's order.
            mine = [
                p
                for p in self.created
                if inside is None and p not in self._moving and p.is_dir() and likeness(place.name, p.name, True) >= 4
            ]
            if mine and (len(mine[-1].parts) <= len(found[0].parts) or not any(p in mine[-1].parents for p in found)):
                return mine[-1]  # made a step ago
            near = {self._beside, self._beside and self._beside.parent, self._front, self.folder}
            return next((p for p in found if p.parent in near), found[0])
        if (film := self.folder_of(place.name, inside)) is not None:
            return film
        if not found:
            where = f" in {inside.name}" if inside else ""
            raise NoFolder(f"I found no folder called \u201c{place.name}\u201d{where}.")
        return self.one(place.name, found, moves)

    def dest(self, place: Place, act: Action, beside: Path | None = None, name: str = "") -> Path:
        """Like `place`, for where something goes: folders that are asked for and
        are not there yet, at any depth, are noted in `act.above`. `beside`:
        where a new one goes when that is not said; `name`: what one without a
        name is called."""
        inside, at, makes = None, place, False
        while at is not None:
            makes, at = makes or at.new or at.maybe, at.inside
        if not makes:
            return self.place(place)
        if place.inside:
            inside = self.dest(place.inside, act, beside, name)
        if not place.new:
            if inside is None or inside not in act.above and not place.maybe:
                try:
                    found = self.place(place) if inside is None else self.named(place, inside)
                    # "Put the files in Shoot in a folder called Media", and Shoot is in Media: not up there
                    if not (place.maybe and inside is None and beside is not None and found in beside.parents):
                        return found
                except NoFolder:
                    if not place.maybe:
                        raise
            elif inside not in act.above:  # "a folder called Media in the Media folder": right in it
                for path in self.entries(inside):
                    if _is_folder(path) and likeness(place.name, path.name, True) >= 4 and path not in self._moving:
                        return path
        where, called = inside or beside or self.front(), place.name or name
        if (cut := re.fullmatch(r"(?P<n>\S.*?) in (?P<at>[A-Z0-9].*)", called)) and (place.inside is None or place.inside.known):
            # "a folder named Rushes in Camping Rest", and there is a folder Camping Rest: it goes in there
            if there := [p for p in self.search(cut["at"], True, None) if likeness(cut["at"], p.name, True) >= 4 and p not in self._moving]:
                where, called = there[0], cut["n"]
        to = self.new_folder(called, where)
        if os.path.lexists(to):
            if place.inside and not place.name:  # a new one was asked for
                to = next(p for i in range(2, 1000) if not os.path.lexists(p := where / f"{to.name} {i}"))
            elif not to.is_dir():
                raise FilesError(f"{where.name} already has a file called {_quoted(to)}.")
            else:
                return to
        act.above.append(to)
        return to

    def folder_of(self, name: str, inside: Path | None) -> Path | None:
        """ "To Run Free media": the Media folder right in To Run Free."""
        words = re.sub(r"'s\b", "", name).split()
        for cut in range(len(words) - 1, 0, -1):
            film, child = " ".join(words[:cut]), " ".join(words[cut:])
            above = [p for p in self.search(film, True, inside) if likeness(film, p.name, True) >= 3]
            for folder in above:
                if right := [p for p in self.entries(folder) if _is_folder(p) and likeness(child, p.name, True) >= 4]:
                    return right[0]
            if above and child.lower() in ("media", "footage", "clips", "exports", "renders"):
                raise NoFolder(f"{_quoted(above[0])} has no {child} folder.")
        return None

    # --------------------------------------------------------------- files

    def of_kind(self, path: Path, kind: str) -> bool:
        if not kind or kind == "item":
            return True
        if kind == "folder":
            return _is_folder(path)
        if _is_folder(path):
            return False
        if kind in ("file", "download"):
            return True
        end = path.suffix.lower().lstrip(".")
        if kind.startswith("."):
            return end == kind[1:] or any(end in same and kind[1:] in same for same in _SAME_KIND)
        if kind == "screenshot":
            return (
                end in _KINDS[kind]
                and re.match(r"screen ?shot|cleanshot|bildschirmfoto|capture d", path.name, re.I) is not None
            )
        return end in _KINDS[kind]

    def shots(self) -> Path:
        """Where macOS puts screenshots: the Desktop, unless it was changed."""
        try:
            where = plistlib.loads((self.home / "Library/Preferences/com.apple.screencapture.plist").read_bytes()).get(
                "location"
            )
            path = Path(str(where).replace("~", str(self.home), 1))
            if where and path.is_dir():
                return path
        except (OSError, ValueError, plistlib.InvalidFileException):
            pass
        return self.home / "Desktop"

    def find(self, what: What, finder_in_front: bool, moves: bool = True) -> list[Path]:
        try:
            return self.find_files(what, finder_in_front, moves)
        except FilesError as exc:
            if (found := self.find_otherwise(what, exc)) is not None:
                return found
            if not what.said:
                raise
            # "Move test video files to Media": a folder with just that name
            inside = self.place(what.source, moves) if what.source else None
            found = [p for p in self.search(what.said, True, inside) if likeness(what.said, p.name, True) >= 4]
            if len(found) != 1:
                raise
            return found

    def find_otherwise(self, what: What, exc: FilesError) -> list[Path] | None:
        """ "The notes in Calc 3" was read as one name, and "the invoice from March" as a folder March."""
        if not what.name or what.every or what.newest or what.selected:
            return None
        if what.source is None and (m := re.fullmatch(r"(.+) (?:in|inside|from) (?:the |my )?(.+)", what.name, re.I)):
            folders = [p for p in self.search(m[2], True) if likeness(m[2], p.name, True) >= 4]
            inner = _what(m[1])
            if len(folders) != 1 or inner is None or not inner.name:
                return None
            found = self.search(inner.name, None, folders[0], (what.kind or inner.kind).replace("item", ""))
            return found if len(found) == 1 else None
        if isinstance(exc, NoFolder) and what.source is not None and what.source.name and what.source.inside is None:
            name = f"{what.name} {what.source.name}"
            found = [p for p in self.search(name, None, None, what.kind) if likeness(name, p.name, _is_folder(p)) >= 3]
            return found if len(found) == 1 else None
        return None

    def find_files(self, what: What, finder_in_front: bool, moves: bool = True) -> list[Path]:
        if what.before:
            if not self.items:
                raise FilesError("Say which file you mean.")
            return self.items
        if what.container:
            if (that := self.that or self.folder or self.before(True)) is None:
                raise FilesError("Say which folder you mean.")
            return [that]
        if what.selected:
            found = self.finder(_SELECTION)
            if not found:
                raise FilesError("Nothing is selected in Finder. Select it first, or say its name.")
            if what.source:  # 23 December: "remove this from my cart" put what was selected in the Trash
                inside = self.place(what.source, moves)
                if any(inside not in p.parents for p in found):
                    raise FilesError(f"What is selected in Finder is not in {inside.name}.")
            return found
        source = self.place(what.source, moves) if what.source else None
        if source is None and what.every and what.name:
            return self.everywhere(what, finder_in_front)
        if source is None and (what.every or what.newest):
            if self.folder is not None:
                source = self.folder
            elif what.kind == "screenshot":
                source = self.shots()
            elif what.kind == "download" or what.newest and not finder_in_front:
                source = self.home / "Downloads"
            elif finder_in_front:
                source = self.front()
            else:
                raise FilesError("Say which folder they are in, such as \u201cfrom Downloads\u201d.")
        if what.every or what.newest:
            found = [
                p
                for p in self.entries(source)
                if self.of_kind(p, what.kind) and (likeness(what.name, p.name, _is_folder(p)) >= 2 if what.name else not self.stays(p))
            ]
            if what.newest:
                found = sorted(found, key=self.added, reverse=True)[: what.newest]
            if not found:
                raise FilesError(f"There is nothing like that in {source.name}.")
            if len(found) > MAX_ITEMS:
                raise FilesError(f"That is {len(found)} files, more than Tantis moves at once.")
            return found
        kind = what.kind if what.kind not in ("item", "document") else ""
        folders = True if kind == "folder" else False if kind else None
        if source is None:
            near = [self.folder] if self.folder else [self.front()] if finder_in_front else []
            for folder in near:
                found = [
                    (likeness(what.name, p.name, _is_folder(p)), p)
                    for p in self.entries(folder)
                    if self.of_kind(p, kind)
                ]
                if (best := max((like for like, _ in found), default=0)) >= 2:
                    return self.some(what, [p for like, p in found if like == best], moves)
        found = self.search(what.name, folders, source, kind)
        if not found and moves and len(names := re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", what.name, flags=re.I)) > 1:
            # "the lab report and the essay"
            parts = [replace(what, name=_strip(n)) for n in names if n]
            if not what.kind:  # "the lab report pdf and the essay"
                parts = [
                    replace(w, source=what.source) if (w := _what(p.name)) and w.name and not w.source else p
                    for p in parts
                ]
            each = [self.find(p, finder_in_front) for p in parts]
            return list(dict.fromkeys(p for one in each for p in one))
        return self.some(what, found, moves)

    def some(self, what: What, found: list[Path], moves: bool) -> list[Path]:
        """One, or as many as were said: "the three lab reports", "both essays". "The lab reports" are those in one folder."""
        if not found and re.search(r"[^\Ws]s$", what.name):
            inside = self.place(what.source, moves) if what.source else None
            found = self.search(what.name[:-1], None, inside, what.kind if what.kind not in ("item", "document") else "")
        if what.count:
            if whole := [p for p in self.search(what.said, None) if likeness(what.said, p.name, _is_folder(p)) >= 3]:
                return [self.one(what.said, whole, moves)]  # "3 Little Pigs" is a name
            if found and len(found) != what.count:
                some = ", ".join(_quoted(p) for p in found[:4])
                raise FilesError(f"You said {what.count}, but {len(found)} {'thing fits' if len(found) == 1 else 'things fit'} \u201c{what.name}\u201d: {some}{' ...' if len(found) > 4 else ''}.")
            return found or [self.one(what.name, found, moves)]
        many = re.search(r"[^\Ws]s$", what.name) and 1 < len(found) <= MAX_ITEMS and len({p.parent for p in found}) == 1
        if many and not any(likeness(what.name, p.name, _is_folder(p)) >= 4 for p in found):
            return found
        return [self.one(what.name, found, moves)]

    def told(self, place: Place, want: str, kind: str = "") -> str:
        """What is in a folder, in words; the newest first."""
        folder = self.place(place, moves=False)
        if not self.allowed(folder) and folder != self.home:
            raise FilesError(f"{folder.name} is not a folder that Tantis looks into.")
        kind = "" if kind in ("item", "file") and want != "count" else kind
        there = [p for p in self.entries(folder) if not kind or (not _is_folder(p) if kind == "file" else self.of_kind(p, kind))]
        there.sort(key=self.added, reverse=True)
        called, many = _called(folder), len(there)
        if not there:
            return f"There is nothing{' like that' if kind else ''} in {called}."
        name = lambda p: p.name.replace(":", "/") + (" (folder)" if _is_folder(p) else "")  # noqa: E731
        if want == "new":
            return f"The newest in {called} is \u201c{name(there[0])}\u201d."
        folders = sum(_is_folder(p) for p in there)
        parts = [f"{n:,} {one if n == 1 else one + 's'}" for n, one in ((many - folders, "file"), (folders, "folder")) if n]
        if want == "count":
            of = {"screenshot": "screenshot", "pdf": "PDF", "image": "picture", "video": "video", "folder": "folder"}.get(kind)
            return f"{called} has {f'{many:,} {of}' + ('' if many == 1 else 's') if of else ' and '.join(parts)}."
        some = there if many <= LISTED else there[: LISTED - 2]
        head = f"{called} has {' and '.join(parts)}" + (":" if some is there else ". The newest:")
        return "\n".join([head, *(f"- {name(p)}" for p in some), *([f"- and {many - len(some):,} more"] if some is not there else [])])

    def everywhere(self, what: What, finder_in_front: bool) -> list[Path]:
        """ "The vibe test JPEGs": in the folder that is open, else wherever they are, when that is one folder."""
        near = self.folder
        if near is None and finder_in_front:
            try:
                near = self.front()
            except FilesError:
                pass  # Finder may not be asked: the search finds them too
        for folder in [near] if near else []:
            if found := [
                p
                for p in self.entries(folder)
                if self.of_kind(p, what.kind) and likeness(what.name, p.name, _is_folder(p)) >= 2
            ]:
                return found
        found = self.search(
            what.name,
            True if what.kind == "folder" else False if what.kind not in ("", "item") else None,
            None,
            what.kind,
            every=True,
        )
        places = list(dict.fromkeys(p.parent for p in found))
        if not found:
            raise FilesError(f"I found nothing called \u201c{what.name}\u201d.")
        if len(places) > 1:
            raise FilesError(
                f"There are some in {', '.join(p.name for p in places[:3])}. Say which folder, or open it in Finder."
            )
        return found

    @staticmethod
    def added(path: Path) -> float:
        """When it was made, changed or put in its folder. Not `st_ctime`: opening an old file sets that too."""
        info = path.lstat()
        return max(info.st_mtime, getattr(info, "st_birthtime", 0), _date_added(path) or info.st_ctime)

    def library(self, path: Path) -> bool:
        """What Photos, Music and TV keep everything in, where they look for it."""
        return path.parent in {self.home / p for p in ("Pictures", "Music", "Movies")} and (
            re.search(r"\.(?:photoslibrary|photolibrary|musiclibrary|tvlibrary)$", path.name, re.I) is not None
            or f"{path.parent.name}/{path.name}" in ("Music/Music", "Music/iTunes", "Movies/TV")
        )

    def stays(self, path: Path) -> bool:
        """Not meant by "everything", or by "the last download": a download that still runs, and the Photos library."""
        return _UNFINISHED.search(path.name) is not None or self.library(path)

    # --------------------------------------------------------------- steps

    def new_folder(self, name: str, where: Path) -> Path:
        name = " ".join(name.replace("/", "-").replace(":", "-").split())[:120] or "untitled folder"
        if name.startswith("."):
            raise FilesError("A folder name cannot start with a dot.")
        path = where / name
        if not self.allowed(path) or not self.allowed(where):
            raise FilesError("Tantis only works with folders in your home folder.")
        return path

    def look_up(self, step: Step, finder_in_front: bool) -> Action:
        """Everything that can go wrong goes wrong here, before anything moves."""
        try:
            return self.looked_up(step, finder_in_front)
        except OSError as exc:  # a card that was pulled out meanwhile
            name = Path(os.fsdecode(exc.filename)) if exc.filename else None
            if name is not None and cards.VOLUMES in name.parents:
                raise FilesError("The card or drive could not be read any more. Nothing was copied.") from None
            raise FilesError(f"{_quoted(name) if name else 'That'} could not be read: {exc.strerror or exc}.") from None

    def looked_up(self, step: Step, finder_in_front: bool) -> Action:
        if step.other is not None:
            try:
                return self.look_up(replace(step, other=None), finder_in_front)
            except NoFolder:
                return self.look_up(step.other, finder_in_front)
        act = Action(step)
        if step.do == "refuse":
            raise FilesError(step.name)
        if step.do == "up":
            act.up, act.words = True, "Went up a folder"
        elif step.do == "undo":
            if (
                self.last is None
                or time.monotonic() - self.last.at > UNDO_S
                or not (self.last.moves or self.last.created or self.last.copied or self.last.cloned)
                or any(in_trash(old) for old, _ in self.last.moves)
            ):
                raise FilesError("There is no move to undo.")
            act.undoes = True
            act.moves = [(b, a) for a, b in reversed(self.last.moves)]
            act.words = f"Put {_count(_ends(self.last.moves))} back"
            if self.last.copied:
                self.look_up_uncopy(act)
            elif self.last.cloned:
                self.look_up_unclone(act)
            elif not self.last.moves:
                act.words = self.unmade_words()
            if self.last.deleted:  # the Trash cannot be looked into
                n = len(self.last.moves)
                act.words = f"Put {_quoted(self.last.moves[0][0]) if n == 1 else f'{n} things'} back"
        elif step.do == "show":
            if step.what is not None:
                found = self.find(step.what, finder_in_front, moves=False)
                act.opens = step.opens and len(found) == 1 and not _is_folder(found[0]) and found[0].suffix.lower().lstrip(".") in _OPENS
                act.show, act.words = found, f"{'Opened' if act.opens else 'Here is' if len(found) == 1 else 'Here are'} {_count(found)}"
            else:
                if step.name == "it" and self.folder is None and self.items and self.before(True):  # "open it", after a move
                    found = [p for p in self.items if os.path.lexists(p)]
                    act.opens = step.opens and len(found) == 1 and not _is_folder(found[0]) and found[0].suffix.lower().lstrip(".") in _OPENS
                    act.show, act.words = found, f"{'Opened' if act.opens else 'Here is' if len(found) == 1 else 'Here are'} {_count(found)}"
                    return act
                try:
                    folder = self.place(step.to, moves=False)
                except NoFolder:  # "show me the lab report in Finder"
                    where = self.place(step.to.inside, moves=False) if step.to.inside else None
                    if not step.to.name or not (found := self.search(step.to.name, False, where)):
                        raise
                    act.show, act.words = found, f"Here {'is' if len(found) == 1 else 'are'} {_count(found)}"
                    return act
                act.show, act.words = (
                    [folder],
                    f"Opened {_called(folder) if folder != self.home else 'your home folder'}",
                )
        elif step.do == "select":
            found = self.find(step.what, finder_in_front, moves=False)
            act.show, act.words = found, f"Selected {_count(found)}"
        elif step.do == "trash":
            self.look_up_trash(step, act, finder_in_front)
        elif step.do == "copy" and step.what.source and step.what.source.disk:
            self.look_up_copy(step, act)
        elif step.do == "create":
            step = self.name_in(step)
            if step.to is None and step.paths and not finder_in_front and not self.folder:
                where = self.home / "Desktop"
            elif step.to is not None:
                where = self.dest(
                    step.to, act, self.folder or (self.front() if finder_in_front else self.home / "Desktop")
                )
            else:
                where = self.place(step.to) if self.folder or finder_in_front else self.home / "Desktop"
            if step.paths:
                self.look_up_tree(step, act, where)
                return act
            path = self.new_folder(step.name, where)
            if os.path.lexists(path):
                if step.name:
                    raise FilesError(f"{where.name} already has \u201c{path.name}\u201d.")
                path = next(p for i in range(2, 1000) if not os.path.lexists(p := where / f"{path.name} {i}"))
            act.create, act.show, act.words = path, [path], f"Made the folder {_quoted(path)} in {where.name}"
        elif step.do == "rename":
            found = self.find(step.what, finder_in_front)
            if step.added is not None:
                self.look_up_added(step.added, act, found)
                return act
            if step.names:
                self.look_up_names(step.names, act, found)
                return act
            if len(found) != 1:
                raise FilesError("Say which one to rename.")
            old = found[0]
            name = " ".join(step.name.replace("/", "-").replace(":", "-").split())[:200]
            if not name.lower().endswith(_ending(old).lower()):
                name += _ending(old)
            if not name or name.startswith("."):
                raise FilesError("That is not a name for a file.")
            act.moves = [(old, old.with_name(name))]
            act.show, act.words = [old.with_name(name)], f"Renamed {_quoted(old)} to \u201c{name}\u201d"
        else:
            self.look_up_move(step, act, finder_in_front)
        for i, (old, new) in enumerate(act.moves):
            # Undoing two steps: these files are back only once their folder is.
            back = [target for _, target in act.moves[:i]] if act.undoes else []
            self.check(old, new, act.undoes, any(target == old or target in old.parents for target in back))
            if act.undoes and not new.parent.is_dir() and not any(p in new.parents for p in back):
                raise FilesError(f"{_quoted(new.parent)}, where it was, is not there any more. Nothing was moved.")
        for old, new in act.clones:
            self.check(old, new, False)
        return act

    def look_up_names(self, names: tuple[str, ...], act: Action, found: list[Path]) -> None:
        """A new name for each, in the order of the old ones: Lab Report 2 before Lab Report 10. One name for all is counted up."""
        found = sorted(found, key=lambda p: [(0, int(w), "") if w.isdigit() else (1, 0, w) for w in words_of(p.name)])
        if len(names) == 1 and len(found) > 1:
            names = tuple(f"{names[0]} {i + 1}" for i in range(len(found)))
        if len(names) != len(found):
            raise FilesError(f"That is {len(names)} names for {len(found)} {'thing' if len(found) == 1 else 'things'}: {', '.join(_quoted(p) for p in found[:4])}{' ...' if len(found) > 4 else ''}. Nothing was renamed.")
        for old, new in zip(found, names, strict=True):
            name = " ".join(new.replace("/", "-").replace(":", "-").split())[:200]
            name += "" if name.lower().endswith(_ending(old).lower()) else _ending(old)
            if not name or name.startswith("."):
                raise FilesError("That is not a name for a file.")
            if name != old.name:
                act.moves.append((old, old.with_name(name)))
        if not act.moves:
            raise FilesError("They have those names already.")
        if len({str(new).lower() for _, new in act.moves}) < len(act.moves):
            raise FilesError("Two of those names are the same. Nothing was renamed.")
        for old, new in act.moves:
            self.check(old, new, False, False)
        act.show = [new for _, new in act.moves]
        act.question = f"Rename {_count(found)}" if len(act.moves) > 1 else ""
        act.words = "Renamed " + ", ".join(f"{_quoted(old)} to \u201c{new.name}\u201d" for old, new in act.moves[:4]) + (f" and {len(act.moves) - 4} more" if len(act.moves) > 4 else "")

    def look_up_added(self, more: naming.Added, act: Action, found: list[Path]) -> None:
        """The same words at the end, or in front, of every name; the ending ".pdf" stays the last."""
        if more.count and more.count != len(found):
            raise FilesError(f"You said {more.count}, but {len(found)} {'is' if len(found) == 1 else 'are'} selected. Nothing was renamed.")
        for old in sorted(found, key=lambda p: -len(p.parts)):  # what is in a folder, before the folder itself
            ending = _ending(old)
            stem = old.name.removesuffix(ending)
            name = naming.added(stem, more.words, more.end) + ending
            if name.startswith(".") or len(name.encode()) > 250:
                raise FilesError("That is not a name for a file.")
            if name != old.name:
                act.moves.append((old, old.with_name(name)))
        if not act.moves:
            raise FilesError(f"\u201c{more.words}\u201d is in {'the name' if len(found) == 1 else 'every name'} already.")
        for old, new in act.moves:
            self.check(old, new, False, False)
        act.show = [new for _, new in act.moves]
        first = act.moves[0][1].name.replace(":", "/")
        act.words = f"Renamed {_quoted(act.moves[0][0])} to \u201c{first}\u201d" if len(act.moves) == 1 else f"Added \u201c{more.words}\u201d to {len(act.moves)} names"

    def look_up_tree(self, step: Step, act: Action, where: Path) -> None:
        """Folders in folders. One that is there already is used, not made again."""
        made = []
        for names in step.paths:
            path = where
            for name in names:
                path = self.new_folder(name, path)
            if os.path.lexists(path) and (names in step.blank or not path.is_dir()):
                raise FilesError(f"{path.parent.name} already has {_quoted(path)}.")
            if names in step.blank:
                act.blank.append(path)
            elif not path.is_dir():
                act.below.append(path)
            made.append(path)
        if not act.below and not act.blank:
            raise FilesError(
                f"{where.name} already has {_quoted(made[0])}{' and the folders in it' if len(made) > 1 else ''}."
            )
        new = [*act.below, *act.blank]
        tops = [p for p in new if p.parent not in new]
        act.it = where.joinpath(*self.new_folder_names(step.at)) if step.at else tops[0]
        act.show = tops if len({p.parent for p in tops}) == 1 else [made[0]]
        n, m = len(act.below), len(act.blank)
        things = " and ".join(f"{c} {w}{'s' if c > 1 else ''}" for c, w in ((n, "folder"), (m, "empty file")) if c)
        if len(new) == 1:
            act.words = f"Made the {'folder' if n else 'empty file'} {_quoted(new[0])} in {new[0].parent.name}"
        elif len(tops) == 1 and tops[0] in act.below:
            rest = " and ".join(
                f"{c} {w}{'s' if c > 1 else ''}" for c, w in ((n - 1, "folder"), (m, "empty file")) if c
            )
            act.words = f"Made the folder {_quoted(tops[0])} in {tops[0].parent.name}, with {rest} in it"
        else:
            act.words = f"Made {things} in {tops[0].parent.name}"

    def new_folder_names(self, names: tuple[str, ...]) -> list[str]:
        return [self.new_folder(n, self.home).name for n in names]

    def name_in(self, step: Step) -> Step:
        """ "A folder called Winter Film in Homework": in Homework when there is one."""
        name, at = (step.name, step.to) if step.do == "create" else (step.to.name, step.to.inside)
        if at is not None or not (
            m := re.fullmatch(r"(.+) (?:in|inside|inside of|into) (?:the |my )?(.+)", name, re.I)
        ):
            return step
        found = self.search(m[2], True)
        if not found or likeness(m[2], found[0].name, True) < 4:
            return step
        inside = Place(name=m[2])
        return (
            replace(step, name=m[1], to=inside)
            if step.do == "create"
            else replace(step, to=replace(step.to, name=m[1], inside=inside))
        )

    def look_up_copy(self, step: Step, act: Action) -> None:
        """From an SD card or USB drive, which is only read. Today's shoot can
        also be on this Mac already: then it moves."""
        what, top = step.what, None
        if step.to.new or step.to.maybe:
            step = self.name_in(step)
        plugged, shoot = cards.disks(), re.match(r"shoot\b ?(.*)", what.source.disk)
        kind = "raw video" if what.kind == "raw file" else what.kind
        try:
            if not shoot or any(d.card for d in plugged):
                top = cards.choose(plugged, f"{shoot[1]} SD card" if shoot else what.source.disk).path
                if what.kind == "raw file":
                    # RAW photos when there are any. "The raw files" of a film camera are all it recorded.
                    clips = cards.footage(top, "raw", self.stop.is_set) or cards.footage(top, "item", self.stop.is_set)
                else:
                    clips = cards.footage(top, what.kind, self.stop.is_set)
            else:
                where = [self.home / "Downloads", self.home / "Desktop"]
                clips = [
                    c
                    for p in where
                    if p.is_dir()
                    for c in cards.footage(p, "media" if kind == "item" else kind, self.stop.is_set, deep=False)
                    if cards.is_camera_file(c.main)
                ]
        except cards.CardError as exc:
            raise FilesError(str(exc)) from None
        word = {
            "video": "videos",
            "picture": "photos",
            "media": "photos or videos",
            "sound": "sound files",
            "raw": "RAW photos",
        }.get(what.kind, "files")
        if what.kind.startswith("."):
            word = f"{' or '.join(k[1:].upper() for k in what.kind.split())} files"
        if not clips:
            raise FilesError(
                f"There are no {word} on \u201c{top.name}\u201d."
                if top
                else f"I see no SD card, and no {word} from a camera in Downloads or on the Desktop."
            )
        asks = ""
        if what.day:
            picked = cards.on_day(clips, what.day)
            if not picked:
                last = cards.on_day(clips, "last")
                said = {"today": "today", "yesterday": "yesterday"}.get(what.day, "that day")
                if top is None:
                    raise FilesError(
                        f"I see no SD card, and nothing from a camera from {said} in Downloads or on the Desktop."
                    )
                asks = f"Nothing on the card is from {said}. Copy the newest, {cards.count_words(last)} from {cards.day_words(last[0].day())}"
                picked = last
            clips = picked
        if what.newest:
            clips = clips[-what.newest :]
        self.plan_copy(act, clips, step.to, top)
        if asks:  # the day is wrong, or the camera's clock is
            act.question, act.always_ask = f"{asks}, to {self.into}", True

    def plan_copy(self, act: Action, clips: list[cards.Clip], place: Place, top: Path | None) -> None:
        """`top`: the card or drive; None when the files are on this Mac and move."""
        if place.new or place.maybe:
            where = self.dest(place.inside, act) if place.inside else self.home / "Downloads"
            card = (
                "Shoot" if top is None else "SD Card" if top.name.lower() in ("untitled", "no name", "") else top.name
            )
            to = self.new_folder(
                place.name or f"{card} {max(clips, key=lambda c: c.main.stat().st_mtime).day()}", where
            )
            if not (place.maybe and to.is_dir()):
                if os.path.lexists(to):
                    to = next(p for i in range(2, 1000) if not os.path.lexists(p := where / f"{to.name} {i}"))
                act.create = to
        else:
            to = self.place(place)
            if not self.allowed(to):
                raise FilesError("Tantis only copies into folders in your home folder.")
        self.target = to
        there = set() if act.create else {_key(p.name) for p in to.iterdir()} if to.is_dir() else set()
        taken: set[str] = set()
        new, have, pairs = [], 0, []

        def busy(name: Path) -> bool:
            deep = len(name.parts) > 1
            return _key(str(name)) in taken or (os.path.lexists(to / name) if deep else _key(name.name) in there)

        # IMG_0001.CR3 and IMG_0001.JPG are one photo: they get the same new name
        shots: dict[tuple, list[cards.Clip]] = {}
        for clip in clips:
            shots.setdefault((clip.main.parent, clip.name.parent, clip.name.stem.lower()), []).append(clip)
        for shot in shots.values():
            i = 1
            while True:
                # Every card starts at Clip0001 again, and the last one's may be here as Clip0001 2
                named = [(c, c.named(i)) for c in shot]
                before = [c for c, names in named if act.create is None and self._same(c.main, to / names[0])]
                if not any(busy(n) for c, names in named if c not in before for n in names):
                    break
                i += 1
            for clip, names in named:
                both = list(zip(clip.files, names, strict=True))
                if clip in before:
                    have += 1  # copied before; what belongs to it may be missing
                    both = [(p, n) for p, n in both[1:] if not busy(n)]
                else:
                    new.append(clip)
                taken.update(_key(str(n)) for _, n in both)
                pairs += [(p, to / n) for p, n in both]
        if not new:
            raise FilesError(f"{to.name} already has {'it' if have == 1 else f'all {have} of them'}.")
        size = sum(p.stat().st_size for p, _ in pairs)
        into = self.into = f"the new folder {_quoted(to)} in {to.parent.name}" if act.create else _called(to)
        if top is None:
            act.moves = pairs
            act.words = f"Moved {cards.count_words(new)} to {into}"
            act.question = f"Move {cards.count_words(new)} to {into}" if len(new) > 1 else ""
        else:
            free = shutil.disk_usage(next(p for p in (to, *to.parents) if p.is_dir())).free
            if size > free - 1e9:
                raise FilesError(
                    f"Nothing was copied: that is {cards.size_words(size)}, and this Mac has {cards.size_words(free)} free."
                )
            act.copies = pairs
            act.words = f"Copied {cards.count_words(new)} ({cards.size_words(size)}) to {into}"
        if have:
            act.words += f". {have} {'was' if have == 1 else 'were'} there already"
        act.show = [to] if act.create or len(pairs[0][1].relative_to(to).parts) > 1 else [pairs[0][1]]

    @staticmethod
    def _same(source: Path, target: Path) -> bool:
        try:
            a, b = source.stat(), target.stat()
        except OSError:
            return False
        return a.st_size == b.st_size and abs(a.st_mtime - b.st_mtime) <= 2

    def look_up_uncopy(self, act: Action) -> None:
        """Undoing a copy: the copies go to the Trash, with the folder made for
        them when there is nothing else in it."""
        mine = [p for p in self.last.copied if p.is_file()]
        if not mine:
            raise FilesError("The copies are not there any more.")
        act.trash = mine
        for folder in self.last.created:
            if folder.is_dir() and {
                Path(a, n) for a, _, names in os.walk(folder) for n in names if n != ".DS_Store"
            } == set(mine):
                act.trash = [folder]
        for path in act.trash:
            self.check(path, None, False)
        act.words = f"Moved the {'copy' if len(mine) == 1 else f'{len(mine)} copies'} to the Trash"

    def look_up_unclone(self, act: Action) -> None:
        mine = [p for p in self.last.cloned if os.path.lexists(p)]
        if not mine:
            raise FilesError("The copies are not there any more.")
        for path in mine:
            self.check(path, None, False)
        act.trash = mine
        words = f"Moved {'the copy' if len(mine) == 1 else f'{len(mine)} copies'} to the Trash"
        act.words = f"{act.words}. {words}" if act.moves else words

    def unmade_words(self) -> str:
        """What undoing "make a folder" removes: only what is still empty."""
        made, full = self.last.created, []
        for path in reversed(made):
            if path.is_dir() and any(p.name != ".DS_Store" and (p in full or p not in made) for p in path.iterdir()):
                full.append(path)
            elif path.is_file() and path.stat().st_size:
                full.append(path)
        gone = [p for p in made if p not in full and os.path.lexists(p)]
        stays = f"{_quoted(full[-1])} is not empty any more, so it stays" if full else ""
        if not gone:
            raise FilesError(f"{stays or 'It is not there any more'}.")
        words = f"Removed the new {'folder' if gone[0].is_dir() else 'file'}{'' if len(gone) == 1 else ' and what was made in it' if gone[0] in gone[-1].parents else 's'}"
        return f"{words}. {stays}" if stays else words

    def copy_selected(self, step: Step, act: Action, found: list[Path]) -> None:
        """ "Move these to Downloads", and they are on a card."""
        files = []
        for path in found:
            if path.is_dir():
                files += [
                    cards.Clip(c.main, Path(path.name) / c.name) for c in cards.footage(path, "whole", self.stop.is_set)
                ]
            else:
                files.append(cards.Clip(path, Path(path.name)))
        if not files:
            raise FilesError("There are no files in that.")
        self.plan_copy(act, files, step.to, cards.VOLUMES / found[0].relative_to(cards.VOLUMES).parts[0])

    def look_up_move(self, step: Step, act: Action, finder_in_front: bool) -> None:
        found = self.find(step.what, finder_in_front)
        if step.to is None:
            return self.look_up_beside(act, found)
        if step.to.new or step.to.maybe:
            step = self.name_in(step)
        if all(cards.VOLUMES in p.parents for p in found):
            return self.copy_selected(step, act, found)
        found = _outermost(found)
        self._beside, self._moving = found[0].parent, set(found)
        name = self.name_for(step.what, found)
        try:
            to = self.dest(step.to, act, found[0].parent, name)
        except NoFolder:
            if not step.what.every or step.what.name:
                raise
            self._moving = set()  # "everything on my desktop in the Old Stuff folder", which is on the desktop itself
            to = self.dest(step.to, act, found[0].parent, name)
        if to in act.above:
            act.create = to
            act.above.remove(to)
        found = [p for p in found if p != to]  # "everything in Downloads to the PDFs folder in Downloads"
        here = [p for p in found if p.parent == to]
        if not found or len(here) == len(found):
            raise FilesError(f"{_count(here) if here else 'That'} {'are' if len(here) > 1 else 'is'} already in {to.name}.")
        taken, names = [], set()
        for p in found:
            if p.parent != to and (_key(p.name) in names or _in_the_way(to / p.name)):
                taken.append(p)  # two of the files can have one name as well
            names.add(_key(p.name))
        act.moves = [(p, to / p.name) for p in found if p.parent != to and (p not in taken or len(found) == 1)]
        if not act.moves:
            raise FilesError(f"{to.name} already has files with those names. Nothing was replaced or moved.")
        sources = {p.parent.name for p, _ in act.moves}
        moving = [p for p, _ in act.moves]
        into = _called(to)
        act.words = f"Moved {_count(moving)} to {into}"
        if act.create and step.to.inside:
            into = f"the new folder {_quoted(to)} in {'the new folder ' if act.above else ''}{to.parent.name}"
            for path in reversed(act.above):
                into += f" in {path.parent.name}"
            act.words = f"Moved {_count(moving)} to {into}"
        if len(taken) and len(found) > 1:
            act.words += f". {len(taken)} stayed, as {to.name} already has {'one' if len(taken) == 1 else 'files'} with that name"
        origin = f" from {sources.pop()}" if len(sources) == 1 else ""
        act.question = f"Move {_count(moving)}{origin} to {into}" if len(moving) > 1 else ""
        act.show = [to / moving[0].name] if len(moving) == 1 and not _is_folder(moving[0]) else [to]
        if step.do == "copy":
            act.clones, act.moves = act.moves, []
            act.words, act.question = act.words.replace("Moved", "Copied", 1), act.question.replace("Move", "Copy", 1)
            act.words = act.words.replace(" stayed, as ", " not copied, as ")

    def look_up_beside(self, act: Action, found: list[Path]) -> None:
        """ "Duplicate the resume": "resume copy.pdf" next to it, as Finder does it."""
        for path in _outermost(found):
            ending = _ending(path)
            stem = path.name.removesuffix(ending)
            names = (path.with_name(f"{stem} copy{f' {i}' if i > 1 else ''}{ending}") for i in range(1, 1000))
            act.clones.append((path, next(p for p in names if not os.path.lexists(p))))
        act.show = [new for _, new in act.clones]
        act.words = f"Made a copy of {_count(found)}"
        act.question = f"Make a copy of {_count(found)}" if len(found) > 1 else ""

    def look_up_trash(self, step: Step, act: Action, finder_in_front: bool) -> None:
        """What is selected goes once. What was only named is shown to the
        user first, unless it is one thing with just that name."""
        found = _outermost(self.find(step.what, finder_in_front))
        if step.what.selected and len(found) > MAX_ITEMS:
            raise FilesError(f"That is {len(found)} files, more than Tantis deletes at once.")
        for path in found:
            self.check(path, None, False)
        act.trash, act.words = found, f"Moved {_count(found)} to the Trash"
        act.question = f"Move {_count(found)} from {found[0].parent.name} to the Trash"
        sure = len(found) == 1 and (
            step.what.before and not (self.last and self.last.copied) or likeness(step.what.name, found[0].name, _is_folder(found[0])) >= 4
        )
        act.always_ask = not (step.what.selected or sure)
        if step.what.before and not self.moved and finder_in_front and not act.always_ask:
            try:  # "it" is the file of the request before, or the one they have clicked on since
                act.always_ask = set(self.finder(_SELECTION)).isdisjoint(found)
            except FilesError:
                act.always_ask = True

    @staticmethod
    def name_for(what: What, found: list[Path]) -> str:
        """ "Vibe Test" for Vibe Test_1.7.2.jpg, Vibe Test_1.8.1.jpg ...: what the names begin with."""
        if len(found) == 1 and _is_folder(found[0]):
            return found[0].name
        start = re.sub(r"[\W_]*\d[\d\W_]*$|[\W_]+$", "", os.path.commonprefix([p.stem for p in found]))
        if what.source and not what.name and _CAMERA_NAME.fullmatch(start):
            return found[0].parent.name  # "all the files in Test video files", and they are Screenshot 1, 2, 3
        if len(found) > 1 and len(start) >= 3:
            return start
        if what.source and what.source.name and not what.name:
            return found[0].parent.name
        return what.name.title() if what.name else "New Folder"

    def check(self, old: Path, new: Path | None, undoes: bool, later: bool = False) -> None:
        """`new`: where it goes, None for the Trash."""
        main = {self.home, *(self.home / p for p in (*_PLACES.values(), "Library", "Applications") if p)}
        back = undoes and in_trash(old)
        if not back and not self.allowed(old) or new is not None and not self.allowed(new):
            raise FilesError("Tantis only moves files in your home folder, and never hidden or system ones.")
        if old in main:
            raise FilesError(f"The {old.name} folder belongs to macOS, so it stays where it is.")
        if self.library(old) and not back:
            raise FilesError(f"{_quoted(old)} is where macOS keeps your photos, music or films, so it stays as it is.")
        if new is not None and (old == new.parent or old in new.parents):
            raise FilesError(f"{_quoted(old)} cannot go into itself.")
        if not back and not later and not os.path.lexists(old):
            raise FilesError(f"{_quoted(old)} is not there any more.")
        if new is None:
            return
        if _in_the_way(new) and not _same_file(old, new):
            raise FilesError(f"{new.parent.name} already has {_quoted(new)}. Nothing was replaced or moved.")

    def carry_out(self, act: Action) -> None:
        """Moves what was looked up, and remembers it for "put it back"."""
        self.finished = False
        try:
            for path in [*act.above, *([act.create] if act.create else []), *act.below]:
                path.mkdir()
                self.created.append(path)
            for path in act.blank:
                path.open("x").close()
                self.created.append(path)
            if act.undoes:  # what was made in a folder that now goes back
                self.unmake({p for _, new in act.moves for p in new.parents})
            for old, new in act.moves:
                if self.stop.is_set():
                    break
                move_one(old, new)
                self.moved.append((old, new))
            for old, new in act.clones:
                if self.stop.is_set():
                    break
                clone_one(old, new)
                self.cloned.append(new)
            for i, (source, target) in enumerate(act.copies):
                if self.stop.is_set():
                    break
                self.progress(i + 1, len(act.copies))
                target.parent.mkdir(parents=True, exist_ok=True)
                if cards.copy_one(source, target, self.stop.is_set, move_one):
                    self.copied.append(target)
            for path in act.trash:
                if self.stop.is_set():
                    break
                self.moved.append((path, trash_one(path)))
            if act.undoes:
                self.unmake()
        except FileExistsError as exc:
            raise FilesError(
                self.part(
                    act,
                    f"{Path(exc.filename2 or exc.filename).parent.name} already has something called \u201c{Path(exc.filename2 or exc.filename).name}\u201d",
                )
            ) from None
        except OSError as exc:
            if act.undoes and self.last.deleted:
                raise FilesError(
                    "It could not be taken out of the Trash. Open the Trash in Finder, right-click it and choose Put Back."
                ) from None
            if act.copies:
                gone = not act.copies[0][0].parent.exists() or exc.errno in (errno.EIO, errno.ENXIO, errno.ENODEV)
                why = (
                    "the disk is full"
                    if exc.errno == errno.ENOSPC
                    else "the card or drive could not be read any more"
                    if gone
                    else exc.strerror or str(exc)
                )
                raise FilesError(f"Stopped: {why}. {len(self.copied)} of {len(act.copies)} copied.") from None
            why = {
                errno.EXDEV: "it is on another disk",
                errno.EACCES: "macOS did not allow it",
                errno.EPERM: "macOS did not allow it",
                errno.ENOSPC: "the disk is full",
            }
            raise FilesError(self.part(act, why.get(exc.errno, exc.strerror or str(exc)))) from None
        self.that, self.finished = None, True
        if act.moves:
            self.items = _ends(act.moves)
            self.folder = self.items[0].parent
            self.that = (
                self.items[0] if not act.create and len(self.items) == 1 and _is_folder(self.items[0]) else self.folder
            )
        elif act.clones:
            self.items = [new for _, new in act.clones]
            self.folder = self.items[0].parent
            self.that = self.items[0] if len(self.items) == 1 and _is_folder(self.items[0]) else self.folder
        elif act.copies:
            self.folder, self.items = self.target, list(self.copied)
        elif act.trash:
            self.folder, self.items = act.trash[0].parent, []
        elif act.create is not None:
            self.folder, self.items = act.create, [act.create]
        elif act.it is not None:
            self.folder, self.items = act.it, act.show if len(act.show) > 1 else [act.it]
        elif act.show:
            first = act.show[0]
            self.folder, self.items = (first if _is_folder(first) else first.parent), act.show

    def unmake(self, needed: set[Path] = frozenset()) -> None:
        """Only ever an empty folder or an empty file, and one that Tantis made."""
        for path in reversed(self.last.created):
            if path in needed or path.is_symlink():
                continue
            if path.is_file() and path.stat().st_size == 0:
                path.unlink()
            elif path.is_dir() and not any(p.name != ".DS_Store" for p in path.iterdir()):
                (path / ".DS_Store").unlink(missing_ok=True)
                path.rmdir()

    def part(self, act: Action, why: str) -> str:
        if act.trash or act.clones:
            done = sum(old in act.trash for old, _ in self.moved) + sum(new in self.cloned for _, new in act.clones)
            return f"Stopped: {why}. {done} of {len(act.trash) + len(act.clones)} {'copied' if act.clones else 'moved to the Trash'}."
        done = sum(m in self.moved for m in act.moves)
        return (
            f"Stopped: {why}. {done} of {len(act.moves)} moved; say \u201cput them back\u201d to undo."
            if done
            else f"Not moved: {why}."
        )

    def done(self) -> Done | None:
        if not (self.moved or self.created or self.copied or self.cloned):
            return None
        items, folder, that = self.items, self.folder, self.that
        if not self.finished:  # it stopped in the middle of its first step
            items = _ends(self.moved) or self.copied or self.cloned or self.created[-1:]
            folder = that = items[0] if _is_folder(items[0]) else items[0].parent
        items = [p for p in items if not in_trash(p)]
        return Done(
            time.monotonic(), list(self.moved), list(self.created), list(self.copied), list(self.cloned), list(items), folder, that
        )
