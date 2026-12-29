""" "Do some research about the ... water bottle. And put that research into a new note."

26 December: the note was a list of Google's filter buttons ("On sale", "17 - 25 ounce", "Reviews", "Cap"). The picture for it was
taken before the page was there, and the note was copied from that picture. Now the text of the page is read, once it has stopped
growing: Google's AI Overview, else the page of a result, else what the results say. The model writes from whole sentences alone,
and each of its lines is checked against them: a number or a name that does not stand there takes its line away.
The steps on the screen are in steps.py (`_ai_overview`, `_page_sentences`, `_from_page`).
"""

from __future__ import annotations

import re
from difflib import get_close_matches

from .cards import name_of, stems
from .look import _ask
from .sources import paragraphs, worth_reading

READ_CHARS = 6000
OVERVIEW_S = 18.0  # it is written while one waits
NO_OVERVIEW_S = 4.0  # the results are there, and it has not even begun

_HEAD = re.compile(r"\W*ai overview\W*", re.I)
_MORE = re.compile(r"\W*show more(?: ai overview)?\W*", re.I)
_BUSY = re.compile(r"\W*(?:generating|searching|thinking|loading|working on it|looking (?:at|through) .{1,30})\b.{0,20}", re.I)
_REFUSED = re.compile(r".{0,20}\b(?:can(?:'|\u2019)?t|cannot|not|unable to)\b.{0,30}\b(?:generate|available|show|create)\b.{0,60}", re.I)
_OVER = re.compile(
    r"\W*(?:(?:ai responses|generative ai|ai overviews?|ai|gemini)\b.{0,20}\b(?:can|may|might|is)\b.{0,12}(?:mistakes|experimental|inaccurate).{0,80}|dive deeper(?: in ai mode)?|ask (?:anything|a follow[\s-]?up)|people also (?:ask|search for)"
    r"|web results?|search results?|related searches|discussions and forums|sponsored(?: results?| products?)?|popular products|more products|products|top stories|videos|images|share (?:more )?feedback)\W*",
    re.I,
)
# What stands on such a page and says nothing of the subject, whole pieces of text only.
_FURNITURE = re.compile(
    r"\W*(?:show (?:more|less|all)|(?:see|view) (?:more|all|less)|read more|learn more|more|less|copy|share|save|listen|feedback|(?:good|bad) response|opens? in (?:a )?new tab|and \d+ more|\d+ sites?|about this result|translate this page"
    r"|(?:these are|showing) results for|search instead for|did you mean|including results for|(?:all|any) (?:filters|time)|tools|ai mode|shopping|news|maps|short videos|forums|verbatim|skip to main content|accessibility help"
    r"|thank you for your feedback.{0,40}|your feedback helps.{0,60}|.{0,60}privacy policy.{0,20}|\S.{0,45}\s?\+\d{1,2})\W*",
    re.I,
)
_MARK = re.compile(r"[\u2022\u25e6\u25aa\u2023\u00b7*]|\d{1,2}[.)]")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _pieces(texts: list[str]) -> list[str]:
    return [t for t in (" ".join(t.split()) for t in texts) if t]


def _sentences(texts: list[str]) -> list[str]:
    """In whole sentences, each point of a list by itself."""
    out, part = [], []
    for t in [*texts, "\u2022"]:
        if _MARK.fullmatch(t):
            out += paragraphs(part)
            part = []
        elif not _FURNITURE.fullmatch(t):
            part.append(re.sub(r"^[\u2022\u25e6\u25aa\u2023]\s*", "", t))
    return [" ".join(p.split()) for p in out]


def overview(texts: list[str]) -> str:
    """Google's AI Overview without what can be pressed in it; "" when the page has none, or not yet."""
    said = _pieces(texts)
    at = next((i for i, t in enumerate(said) if _HEAD.fullmatch(t) or t.lower() == "ai" and _HEAD.fullmatch(" ".join(said[i : i + 2]))), None)
    if at is None:
        return ""
    out: list[str] = []
    for t in said[at + 1 :]:
        if out and _OVER.fullmatch(t) or sum(map(len, out)) > READ_CHARS:
            break
        if not (_HEAD.fullmatch(t) or t.lower() == "overview" and not out or _BUSY.fullmatch(t) or _OVER.fullmatch(t)):
            out.append(t)
    if out and _REFUSED.fullmatch(out[0]):
        return ""
    lines = _sentences(out)
    return "\n".join(lines) if sum(len(s.split()) for s in lines if len(s.split()) >= 6) >= 25 else ""


def is_coming(texts: list[str]) -> bool:
    """Its heading stands there, and Google has not said that there is none."""
    said = _pieces(texts)
    at = next((i for i, t in enumerate(said) if _HEAD.fullmatch(t)), None)
    return at is not None and not any(_REFUSED.fullmatch(t) for t in said[at + 1 : at + 4])


def show_more(controls: list[dict], height: int) -> tuple[int, int] | None:
    """The button that unfolds the overview: the first "Show more" under its heading, in its column and on the screen."""
    head = min((el for el in controls if _HEAD.fullmatch(name_of(el))), key=lambda el: el["y"], default=None)
    if head is None:
        return None
    spots = [
        (el["y"] + el["h"] // 2, el["x"] + el["w"] // 2) for el in controls
        if el.get("role") == "AXButton" and _MORE.fullmatch(name_of(el)) and el["y"] > head["y"] and head["x"] - 60 < el["x"] + el["w"] // 2 < head["x"] + 900
    ]  # fmt: skip
    y, x = min(spots, default=(height, 0))
    return (x, y) if y < height else None


def _without_menus(pieces: list[str]) -> list[str]:
    """Three and more short names in a row are a menu, tabs or filters, not a sentence."""
    out, run = [], []
    for t in [*pieces, ""]:
        if t and len(t.split()) <= 4 and re.match(r"[A-Z\d]", t) and not re.search(r"[.!?,:;]$", t):
            run.append(t)
            continue
        out += run if len(run) < 3 else []
        run = []
        out += [t] if t else []
    return out


def substance(texts: list[str], searched: str, most: int = 0) -> str:
    """The sentences of a page that are about the subject; "" when it has none. Buttons, tabs, the words of the search and ads are none.
    `most`: letters, for a model that reads more than the small one."""
    whole, skip, pieces = [], 0, _pieces(texts)
    # "Search instead for", then the words of the search: the page itself begins after them.
    top = max((i + 2 for i, t in enumerate(pieces) if re.fullmatch(r"\W*(?:search instead for|did you mean)\W*", t, re.I)), default=0)
    for line in _sentences(_without_menus(pieces[top:])):
        if re.match(r"\W*sponsored\b", line, re.I):
            skip = 3  # the ad's own words come after it
        elif skip:
            skip -= 1
        elif len(line.split()) >= 7 and not re.search(r"\b(?:cookies|sign in|log in|privacy policy|terms of service|newsletter|subscribe|all rights reserved)\b", line, re.I) and len(stems(line) - stems(searched)) >= 4:
            whole.append(line)
    whole = list(dict.fromkeys(whole))
    text = "\n".join(whole)
    if len(text) > (most or READ_CHARS):
        text = worth_reading(whole, searched, *([most] if most else [])) if searched else text[: most or READ_CHARS]
    return text if len(text.split()) >= 30 else ""


PROMPT = """The user said: "{task}"
This is what the web says about it:
---
{text}
---
Write a note from this text alone.
First line: a title of two to six words: the name and what it is, such as "Acme garden chair"; both names when two things are compared. Spelled as in the text: the user spoke, so a name in their words may be spelled wrong.
Second line: one sentence that says what it is.
Then four to eight lines that begin with "- ", each one short sentence with a fact worth knowing: one line for each kind or model, with its price, and lines for sizes, dates, what is good, and what people complain about. Take facts from all parts of the text.
Copy every name and number exactly as it is written there. Write nothing that is not in the text, and nothing about the note, the website or the user. If the text is about something else than what the user asked for, reply only: none."""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.lower()))


def checked(said: str, text: str) -> str:
    """The note without the lines that the text does not bear out; "" when too little is left."""
    lines = [" ".join(line.replace("*", "").strip(" \"`#").split()) for line in said.splitlines()]
    lines = [line for line in lines if line and not re.fullmatch(r"-+", line)]
    if not lines or re.match(r"\W*none\b\W*$", lines[0], re.I):
        return ""
    there, numbers = _words(text), set(_NUMBER.findall(text))
    names = {w for w in re.findall(r"[^\W\d_]+", text) if w[0].isupper()}

    def right(line: str) -> str:
        """With its names as they stand there; "" with one that does not."""
        for spelled in re.findall(r"\b(?:[A-Za-z]-){2,}[A-Za-z]\b", line):  # "L-A-R-Q" is how the user said a name
            word = spelled.replace("-", "")
            if spelled not in text or word.lower() in there:
                line = line.replace(spelled, word)
        if any(n not in numbers for n in _NUMBER.findall(line)):
            return ""
        for m in reversed(list(re.finditer(r"(?<=[\w,;)] )[A-Z][^\W\d_]{2,}|\b[A-Z]{3,}\b", line))):
            if m[0].lower() in there or m[0].lower().rstrip("s") in there:
                continue
            near = get_close_matches(m[0], names, 1, 0.7)
            if not near:
                return ""
            line = line[: m.start()] + near[0] + line[m.end() :]
        return line

    title = re.sub(r"^(?:-|title:|name:)\s*", "", lines[0], flags=re.I).rstrip(".:")
    title = right(title) if len(title.split()) <= 12 else ""
    rows, what = [], ""
    for line in lines[1:] if title else lines:
        bare = right(re.sub(r"^(?:[-\u2022]|\d+[.)])\s+", "", line))
        if len(bare.split()) < 2 or not 10 <= len(bare) <= 320 or _FURNITURE.fullmatch(bare) or bare in rows:
            continue
        bare = bare[0].upper() + bare[1:]
        if not what and not rows and not re.match(r"[-\u2022]", line):
            what = bare
        else:
            rows.append(bare)
    if len(rows) + bool(what) < 3 or not title:
        return ""
    return "\n".join([title[:1].upper() + title[1:], *([what] if what else []), *(f"- {row}" for row in rows[:9])])


async def note_from(provider, task: str, text: str) -> str:
    """The note that the user wants, from that text; "" when it does not have it."""
    if not text:
        return ""
    prompt = PROMPT.format(task=" ".join(task.split())[:400], text=text[:READ_CHARS])
    return checked(await _ask(provider, prompt, None, 460, 30.0, lines=True), text)
