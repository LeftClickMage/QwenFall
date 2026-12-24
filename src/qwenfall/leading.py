"""The first step of a request, done while the user is still speaking.

"Open Google, then look up the weather and ...": by the time the sentence is
over, Google is open (the owner's wish, 19 December). Only steps that code
understands without a model, that show something, and that change nothing:
opening a known website or app, and a search on a website. A step counts once
the words after it have begun another one, so "open Google Docs" never opens
Google first.
"""

from __future__ import annotations

import re

from . import instant
from .websites import plays_one, site_search, website

_NEXT = r"(?:[\s,.;]+(?:and\s+then|then|and(?:\s+(?:after\s+that|also))?|after\s+that|also)\b[\s,]*|[,.;]\s+)"
_SPLIT = re.compile(_NEXT, re.I)
_OPENS = re.compile(
    r"(?:open|launch|start|pull\s+(?:up|open)|bring\s+up|go\s+(?:on\s+)?to|go\s+on)(?:\s+up)?\s+(?P<name>.+)", re.I
)
# What the words after a step may begin with; else they may belong to its name.
_VERB = re.compile(
    r"(?:(?:please|can you|could you|i want you to|just|uh|um|now)\s+)*(?:open|look|search|find|go|click|press|type|write|play|watch|scroll|show|tell"
    r"|pull|bring|make|create|read|summari[sz]e|give|get|check|see|select|choose|pick|add|put|send|copy|start|log|sign|navigate|buy|order"
    r"|download|do|solve|answer|what|who|how|when|where|why)\b",
    re.I,
)
# What is in front as they speak. With Notes opened first, "open Notes and close this window" closed that of Notes (23 December).
_SHOWN = re.compile(r"\b(?:this|that|the current|my current)\s+(?:\w+\s+)?(?:window|tab|page|app)\b", re.I)


def _safe(step: str, app: str | None, platform: str) -> str | None:
    """What to open for this step, or None when it is not one to do ahead."""
    said = instant._POLITE.sub("", step.strip()).strip(" .,!?")
    said = re.sub(r"^i\s+want\s+you\s+to\s+", "", said, flags=re.I)
    if found := site_search(said):
        return (
            None if instant._hunts_someone(said) or plays_one(said) else found[0]
        )  # a video to play opens its own search
    if (m := _OPENS.fullmatch(said)) is None:
        return None
    name = re.sub(r"\s+(?:for me|real quick|quickly)$", "", m["name"].strip(), flags=re.I)
    if site := website(name):
        return site
    return name if instant.plain_name(name) in instant._COMMON_APPS and platform == "macos" else None


def first_step(text: str, app: str | None = None, platform: str = "macos") -> tuple[str, str, str] | None:
    """(the step's words, what to open, the words after it) when `text` begins
    with a step that can be done now and has gone on to the next one."""
    if len(text) > 600 or '"' in text:
        return None
    for m in _SPLIT.finditer(text):
        step, rest = text[: m.start()], text[m.end() :]
        if not rest.strip():
            return None
        if opens := _safe(step, app, platform):
            return (step, opens, rest) if _VERB.match(rest.strip()) and not _SHOWN.search(rest) else None
        if instant._POLITE.sub("", step.strip() + " x x").strip() != "x x":
            return None  # the first step is one for the model: nothing after it either
    return None


def what_is_left(text: str, step: str, opened: str, app: str | None = None, platform: str = "macos") -> str:
    """What still has to run of `text` after its first step did. The rest
    alone, when it means the same alone: "look up cat videos" after "open
    YouTube" does not, nor does "write a list" after "open Notes". "" when
    that step was all."""
    rest = without_step(text, step)
    if not rest:
        return text if rest is None else ""
    if site_search(text.strip()) or _SHOWN.search(rest):
        return text  # one search on that site, which needs no model; or about what was there before
    if (
        re.search(r"^https?://(?:www\.)?google\.com/?$", opened)
        or instant.match(rest, platform=platform, app=app) is not None
    ):
        return rest
    return text


def without_step(text: str, step: str) -> str | None:
    """The final words after a step that was done already; None when they do
    not begin with it: speech is read again at the end, and may differ."""

    def plain(s: str) -> list[str]:
        return re.findall(r"[^\W_]+", s.lower())

    want, at = plain(step), 0
    for m in re.finditer(r"[^\W_]+", text):
        if at < len(want) and m[0].lower() == want[at]:
            at += 1
            if at == len(want):
                rest = re.sub(rf"^(?:{_NEXT}|[\s,.;:!?]+)", "", text[m.end() :], flags=re.I).strip()
                return rest[:1].upper() + rest[1:] if re.search(r"[^\W_]", rest) else ""
        else:
            return None
    return None
