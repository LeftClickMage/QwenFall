"""Lists that stand in a page as text: "find all Netflix approved cameras", "all iPhones that get the new software".

27 December, the owner's tests: such pages carry no shop data with prices (products.py reads that). Here gpt-oss picks the
entries out of the page's text, and code keeps only what is literally there: a name that the page does not have is dropped,
and so is a state or a price that does not stand near its name. Photos are found by their place in the page.
"""

from __future__ import annotations

import asyncio
import re
import time
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from ..providers.base import Message

PART = 24_000  # characters of a page for one question
PARTS = 4
NEAR = 500  # characters between a name and what is said of it, without spaces
SHELL = 1500  # characters: a page with less has to be run by a browser first
MOST_PAGES = 120  # of single entries, for their photos

_SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "template", "iframe"}
_BLOCK = set("p div li h1 h2 h3 h4 h5 h6 section article br td th tr a button ul ol dl dt dd header main figure figcaption table tbody thead aside form label option summary details".split())
_ROW = {"tr", "li", "article"}
_VOID = {"br", "img", "input", "meta", "link", "hr", "source", "wbr", "area", "base", "col", "embed", "track"}


def flat(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


@dataclass
class Page:
    url: str
    title: str = ""
    pieces: list[tuple[str, int]] = field(default_factory=list)  # (text, the row it is in; 0: none)
    images: list[tuple[int, int, str, str]] = field(default_factory=list)  # (pieces before it, row, address, alt)
    links: dict[str, str] = field(default_factory=dict)  # the text of a link, flat -> its address
    cover: str = ""  # og:image

    @property
    def text(self) -> str:
        return "\n".join(t for t, _ in self.pieces)


class _Reader(HTMLParser):
    def __init__(self, url: str, skip: set[str]):
        super().__init__(convert_charrefs=True)
        self.page, self.skip = Page(url), skip
        self.now: list[str] = []
        self.closed = 0  # inside so many tags that are left out
        self.rows, self.count = [], 0
        self.link, self.said = "", ""
        self.in_title = False

    def flush(self) -> None:
        said = " ".join("".join(self.now).split())
        self.now = []
        if said and (not self.page.pieces or self.page.pieces[-1][0] != said):
            self.page.pieces.append((said, self.rows[-1] if self.rows else 0))

    def handle_starttag(self, tag, attrs):
        if tag in self.skip:
            self.closed += 1
        if self.closed:
            return
        a = {k: v or "" for k, v in attrs}
        if tag in _BLOCK:
            self.flush()
        if tag in _ROW:
            self.count += 1
            self.rows.append(self.count)
        if tag == "title":
            self.in_title = not self.page.title
        elif tag == "a" and a.get("href"):
            self.link, self.said = a["href"], ""
        elif tag == "meta" and a.get("property") == "og:image" and a.get("content"):
            self.page.cover = urljoin(self.page.url, a["content"])
        elif tag == "img":
            src = next((s for s in (a.get("src", ""), a.get("data-src", ""), a.get("data-lazy-src", ""), a.get("srcset", "").split(" ")[0].rstrip(",")) if s and not s.startswith("data:")), "")
            small = any(re.fullmatch(r"\d{1,2}(?:px)?", a.get(k, "")) and int(re.match(r"\d+", a[k])[0]) < 48 for k in ("width", "height"))
            if src and not small and not re.search(r"\.svg(?:$|[\s?])|\b(?:logo|icon|avatar|sprite|pixel|badge)\b", f"{src} {a.get('alt', '')}", re.I):
                self.page.images.append((len(self.page.pieces) + bool("".join(self.now).strip()), self.rows[-1] if self.rows else 0, urljoin(self.page.url, src), a.get("alt", "")))

    def handle_startendtag(self, tag, attrs):
        if tag not in self.skip:
            self.handle_starttag(tag, attrs)
            if tag not in _VOID:
                self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self.skip:
            self.closed = max(0, self.closed - 1)
            return
        if self.closed:
            return
        if tag in _BLOCK:
            self.flush()
        if tag in _ROW and self.rows:
            self.rows.pop()
        if tag == "title":
            self.in_title = False
        elif tag == "a" and self.link:
            if key := flat(self.said):
                self.page.links.setdefault(key, urljoin(self.page.url, self.link))
            self.link = ""

    def handle_data(self, data):
        if self.in_title:
            self.page.title += data
        elif not self.closed:
            self.now.append(data)
            if self.link:
                self.said += data


def read(html: str, url: str) -> Page:
    """The page in pieces of text, with its pictures and links in their places; without menus and scripts."""
    page = Page(url)
    for skip in (_SKIP, _SKIP - {"nav", "footer", "template"}):  # a menu that is never closed takes all of the page with it
        r = _Reader(url, skip)
        try:
            r.feed(html)
            r.close()
        except (AssertionError, ValueError):
            pass
        r.flush()
        page = r.page
        if len(page.text) >= SHELL:
            break
    page.title = " ".join(page.title.split())
    return page


# ------------------------------------------------------------------ the entries
PICK = """Below is the text of a web page, one piece per line. The user wants a list of {subject}.
Write every one of them that the page names, each on its own line as {row}, copied exactly as the page has it{dash}. Leave out what is not one of them: menus, headings, the name of a whole group, articles, accessories, and those that the page says do not belong. Write nothing else. If the page lists none of them, reply NONE.

{text}"""
ORDER = """The user wants a complete list of {subject}. These are results of a web search:
{rows}
Which pages most likely have the complete and current list? Best first: the page of the maker or organisation that decides it, then others that promise the whole list, the newest first. Leave out news about a single one, questions and videos.
Reply with two lines and nothing else. The first: the main website of the one maker or organisation that makes them or decides which they are, such as SITE: nasa.gov, or SITE: none. The second: the numbers of the pages with commas between them, such as PAGES: 4, 2, 7"""


@dataclass
class Entry:
    name: str
    at: int  # the piece it stands in
    told: dict[str, str] = field(default_factory=dict)  # "state": "Maine"
    photo: str = ""
    link: str = ""


async def _said(model, prompt: str, tokens: int, seconds: float) -> str:
    out = ""
    try:
        async with asyncio.timeout(seconds):
            async for piece in model.stream([Message("user", prompt)], max_tokens=tokens):
                out += piece
    except Exception:  # what came until then is checked like the rest
        pass
    return out.translate({0x2010: "-", 0x2011: "-", 0xA0: " ", 0x202F: " "})


async def in_order(model, subject: str, links: list) -> list[tuple[object, bool]]:
    """(result, whether it is the official one), the best first; those that are left out come last."""
    links = links[:12]
    rows = "\n".join(f"{i}. {s.title} ({s.url[:120]})" for i, s in enumerate(links, 1))
    said = await _said(model, ORDER.format(subject=subject, rows=rows), 1500, 45) if len(links) > 1 else ""
    site = m[1].lower().removeprefix("www.") if (m := re.search(r"SITE:\s*(?:https?://)?([\w-]+(?:\.[\w-]+)+)", said, re.I)) else ""
    pages = said[m.end() :] if (m := re.search(r"PAGES:", said, re.I)) else ""
    order = list(dict.fromkeys(int(n) - 1 for n in re.findall(r"\b\d{1,2}\b", pages) if 1 <= int(n) <= len(links)))

    def theirs(url: str) -> bool:
        """27 December: told to mark the official page, it once marked a shop's, with half of the cameras. The address decides."""
        host = (urlsplit(url).hostname or "").lower()
        return bool(site) and (host == site or host.endswith("." + site)) and not re.match(r"(?:discussions?|community|forums?|answers)\b", host)

    rest = [i for i in range(len(links)) if i not in order]
    # Theirs first, also when the model left it out.
    return sorted(((links[i], theirs(links[i].url)) for i in (*order, *rest)), key=lambda x: not x[1])


def _parts(page: Page, most: int) -> list[str]:
    """The text in parts that end with a piece."""
    out, now, size = [], [], 0
    for text, _ in page.pieces:
        text = text[:600]
        if size + len(text) > PART:
            out.append("\n".join(now))
            now, size = [], 0
        now.append(text)
        size += len(text) + 1
    return [*out, "\n".join(now)][:most]


def checked(said: str, page: Page, columns: tuple[str, ...]) -> list[Entry]:
    """The rows of the model's reply whose name is on the page, with what stands near it there."""
    whole, starts, exact = "", [], {}
    for i, (text, _) in enumerate(page.pieces):
        starts.append(len(whole))
        whole += (f := flat(text))
        exact.setdefault(f, []).append(i)
    out: dict[str, Entry] = {}
    for line in said.splitlines():
        cells = [c.strip() for c in re.sub(r"^\s*(?:[-*\u2022]|\d{1,3}[.)])\s+", "", line).strip().strip("|").split("|")]
        name = re.sub(r"[*`]+", "", cells[0]).strip(" .,;:")
        key = flat(name)
        if len(key) < 2 or len(name) > 120 or name.upper() == "NONE" or key in out or key not in whole:
            continue
        # A name can stand in a menu too: where it is a piece by itself, the last time; else the first time that it is said.
        found = exact.get(key) or [max(0, bisect_right(starts, whole.find(key)) - 1)]
        told, at = {}, found[-1]
        for label, value in zip(columns, cells[1:], strict=False):
            value = value.strip(" .,;")
            if (v := flat(value)) and len(value) <= 80:
                here = [i for i in found if v in whole[max(0, starts[i] - NEAR) : starts[i] + len(key) + NEAR]]
                if here:
                    told[label], at = value, here[-1]
        out[key] = Entry(name, at, told, link=page.links.get(key, ""))
    return list(out.values())


def place_photos(entries: list[Entry], page: Page) -> int:
    """The picture of each by where it stands: in its row, with its name, or always just before or after it."""
    if not entries or not page.images:
        return 0
    by_place = sorted(entries, key=lambda e: e.at)
    in_row: dict[int, list[Entry]] = {}
    for e in entries:
        if row := page.pieces[e.at][1]:
            in_row.setdefault(row, []).append(e)
    for e in entries:
        row = page.pieces[e.at][1]
        if row and len(in_row[row]) == 1:
            e.photo = next((src for _, r, src, _ in page.images if r == row), "")
        if not e.photo:
            others = [flat(o.name) for o in entries if o is not e and flat(e.name) in flat(o.name)]
            e.photo = next((src for _, _, src, alt in page.images if flat(e.name) in flat(alt) and not any(o in flat(alt) for o in others)), "")
    left = [e for e in by_place if not e.photo]
    if len(left) * 2 > len(entries):
        ends = [-1, *(e.at for e in by_place), len(page.pieces)]
        best: dict[int, str] = {}
        for side in (0, 1):  # before its name, after its name
            got = {}
            for i, e in enumerate(by_place):
                span = (ends[i] + 1, e.at + 1) if side == 0 else (e.at + 1, ends[i + 2] + 1)
                if len(near := [src for at, _, src, _ in page.images if span[0] <= at < span[1] and abs(at - e.at) < 12]) == 1:
                    got[id(e)] = near[0]
            if len(got) > len(best):
                best = got
        if len(best) * 10 >= len(entries) * 7 and len(set(best.values())) * 10 >= len(best) * 8:
            for e in left:
                e.photo = best.get(id(e), "")
    return sum(bool(e.photo) for e in entries)


async def entries_of(model, page: Page, subject: str, columns: tuple[str, ...], stopping: Callable[[], bool], words: list[str], official: bool = True) -> list[Entry]:
    """All that this page lists of them; of a page that is not the official one, what is read in a minute."""
    until = time.monotonic() + (150 if official else 50)
    row, found = " | ".join(("name", *columns)), {}
    for part in _parts(page, PARTS if official else 2):
        left = until - time.monotonic()
        if stopping() or left < 5:
            break
        if words and not any(w in flat(part) for w in words):
            continue
        said = await _said(model, PICK.format(subject=subject, row=row, dash=', with "-" where the page does not say it' if columns else "", text=part), 7000, min(left, 120))
        for e in checked(said, page, columns):
            have = found.setdefault(flat(e.name), e)
            if len(e.told) > len(have.told):
                found[flat(e.name)] = e
    return sorted(found.values(), key=lambda e: e.at)


async def photos_of_their_pages(entries: list[Entry], page: Page, fetch: Callable, stopping: Callable[[], bool]) -> None:
    """For those without a picture that lead to a page of their own on the same site: that page's main picture, or, where the
    site gives all pages the same one, the one with their name."""
    named: dict[int, tuple[str, str]] = {}
    gate, host = asyncio.Semaphore(6), urlsplit(page.url).hostname
    todo = [e for e in entries if not e.photo and e.link and urlsplit(e.link).hostname == host][:MOST_PAGES]

    async def one(e: Entry) -> None:
        async with gate:
            if stopping():
                return
            raw, at = await fetch(e.link)
            if raw:
                own = await asyncio.to_thread(read, raw.decode("utf-8", "replace"), at)
                named[id(e)] = own.cover, next((src for _, _, src, alt in own.images if flat(e.name) in flat(alt)), "")

    await asyncio.gather(*(one(e) for e in todo))
    times = Counter(cover for cover, _ in named.values())
    for e in todo:
        cover, by_name = named.get(id(e), ("", ""))
        # Two parks may share a page; the site's own picture is on all of them.
        e.photo = cover if cover and (times[cover] == 1 or times[cover] * 10 <= len(named)) else by_name
