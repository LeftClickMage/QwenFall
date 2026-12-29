"""Photos for the bubble: "show me a photo of a seal" is answered at the top right, and no browser is opened.

The owner, 29 December: the photo in the bubble is "a good middle ground" between a page of results on the screen and an answer
in words. DuckDuckGo's page of pictures is read in the web view that nobody sees (as for a Hidden Lookup), with its strict safe
search. The pictures come through DuckDuckGo, so the sites they are from do not learn who looks. A click opens the page of one.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO
from urllib.parse import parse_qs, quote_plus, unquote, urlsplit

import httpx
from PIL import Image, ImageDraw, ImageFont

from ..types import Frame
from . import lookup
from .look import _ask

PAGE = "https://duckduckgo.com/?iax=images&ia=images&kp=1&kbj=1&kl=us-en&q="  # strict, and without those that an AI made
THROUGH = "external-content.duckduckgo.com"
SEARCH_S = 9.0
CHECK_S = 3.0
SMALLEST = 4_000  # bytes: less is an empty or broken picture
SEVERAL = 3

# They print their name across the picture, or show it only after signing in.
_STOCK = re.compile(r"(?:^|\.)(?:alamy|shutterstock|dreamstime|gettyimages|istockphoto|istock|depositphotos|123rf|bigstockphoto|stock\.adobe|agefotostock|masterfile|canstockphoto|vectorstock|freepik|stockcake|pinterest|facebook|instagram|tiktok|ebay|etsy|redbubble|teepublic|zazzle|amazon)\.", re.I)
# Not a photo of the thing itself, unless that was asked for.
_DRAWN = re.compile(r"\b(?:clip\s?art|vector|cartoon|coloring|colouring|drawing|sketch|logo|icon|svg|png|template|how to draw|tattoo|t-?shirt|sticker|poster|meme|wallpaper|diagram|quiz|toy|plush|costume|ai[- ]generated|premium ai|ai image)s?\b", re.I)
_SMALL_WORDS = {"a", "an", "the", "of", "at", "in", "on", "and", "or", "for", "from", "with", "to", "by", "new", "some"}


@dataclass(frozen=True)
class Photo:
    title: str
    address: str  # of the picture, by way of DuckDuckGo
    page: str  # where it is from
    width: int = 0
    height: int = 0

    @property
    def site(self) -> str:
        return lookup._host(self.page)


class _Figures(HTMLParser):
    """`<figure><img src alt><span>1024 × 711</span> ... <a href=page><h3 title=...>`"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found: list[Photo] = []
        self.now: dict | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "figure":
            self.now = {"title": "", "address": "", "page": "", "size": (0, 0)}
        elif self.now is None:
            return
        elif tag == "img" and not self.now["address"] and "/iu/" in (a.get("src") or ""):
            self.now["address"], self.now["title"] = a["src"], a.get("alt") or ""
        elif tag == "a" and not self.now["page"] and (a.get("href") or "").startswith("http"):
            self.now["page"] = a["href"]
        elif tag == "h3" and a.get("title"):
            self.now["title"] = a["title"]

    def handle_data(self, data):
        if self.now is not None and (m := re.fullmatch(r"\s*(\d{2,5})\s*[×x]\s*(\d{2,5})\s*", data)):
            self.now["size"] = int(m[1]), int(m[2])

    def handle_endtag(self, tag):
        if tag == "figure" and self.now is not None:
            n, self.now = self.now, None
            if n["address"] and n["page"] and urlsplit(n["address"]).hostname == THROUGH and urlsplit(n["address"]).scheme == "https":
                self.found.append(Photo(" ".join(n["title"].split()), n["address"], n["page"], *n["size"]))


def photos(page_html: str) -> list[Photo]:
    """The pictures of DuckDuckGo's page of results, in its order, each once."""
    reader = _Figures()
    reader.feed(page_html)
    once: dict[str, Photo] = {}
    for p in reader.found:
        once.setdefault((parse_qs(urlsplit(p.address).query).get("u") or [p.address])[0], p)
    return list(once.values())


def _words(text: str) -> set[str]:
    return {re.sub(r"(?:'s|es|s)$", "", w) for w in re.findall(r"[^\W_]+(?:'s)?", text.lower())} - _SMALL_WORDS


def ranked(found: list[Photo], of: str) -> list[Photo]:
    """Best first: its title or address names the thing, no name printed across it, large enough, not very long or tall. In
    all else the search engine's own order."""
    wanted, drawn = _words(of), _DRAWN.search(of)

    def rank(item: tuple[int, Photo]) -> float:
        i, p = item
        named = len(wanted & _words(f"{p.title} {unquote(urlsplit(p.page).path)}")) / max(1, len(wanted))
        shape = p.width / p.height if p.width and p.height else 1.3
        return (
            i * 0.05 - 2.0 * named + 1.5 * bool(_STOCK.search("." + p.site)) + (0 if drawn else 0.8 * bool(_DRAWN.search(p.title)))
            + 0.6 * (bool(p.width) and min(p.width, p.height) < 300) + 0.5 * (not 0.6 <= shape <= 2.1)
        )  # fmt: skip

    return [p for _, p in sorted(enumerate(found[:40]), key=rank)]


async def loads(client: httpx.AsyncClient, photo: Photo) -> bytes:
    """The picture as it came; b"" for one that cannot be shown."""
    try:
        reply = await client.get(photo.address)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, OSError):
        return b""
    there = reply.status_code == 200 and reply.headers.get("content-type", "").startswith("image/") and len(reply.content) >= SMALLEST
    return reply.content if there else b""


ACROSS, DOWN, CELL = 3, 2, (320, 240)
PICK_PROMPT = """Someone asked: "{asked}"
Here are {count} pictures with their numbers. Which of them show {of}, as most people mean that word? Leave out drawings, products and people that only carry the name. Reply with only the numbers, the best and clearest picture first, or none."""
PICK_S = 8.0


def sheet(pictures: list[bytes]) -> Frame | None:
    """The pictures side by side, each with its number, for the local model to look at."""
    rows = (len(pictures) + ACROSS - 1) // ACROSS
    page = Image.new("RGB", (CELL[0] * ACROSS, CELL[1] * rows), "white")
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(34)
    for i, raw in enumerate(pictures):
        x, y = i % ACROSS * CELL[0], i // ACROSS * CELL[1]
        try:
            with Image.open(BytesIO(raw)) as im:
                im.draft("RGB", (CELL[0] * 2, CELL[1] * 2))
                small = im.convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
        small.thumbnail((CELL[0] - 8, CELL[1] - 8))
        page.paste(small, (x + (CELL[0] - small.width) // 2, y + (CELL[1] - small.height) // 2))
        draw.rectangle((x + 4, y + 4, x + 40, y + 44), fill="black")
        draw.text((x + 22, y + 24), str(i + 1), fill="white", font=font, anchor="mm")
    out = BytesIO()
    page.save(out, "JPEG", quality=85)
    return Frame(out.getvalue(), page.width, page.height, 0.0)


async def picked(provider, asked: str, of: str, there: list[tuple[Photo, bytes]]) -> list[Photo]:
    """Those that show what was meant, as the local model sees them: "a seal" found a kit of seals for a pump first (29
    December). Without an answer the order stays."""
    first, rest = there[: ACROSS * DOWN], [p for p, _ in there[ACROSS * DOWN :]]
    order = [p for p, _ in first]
    if provider is None or len(first) < 2:
        return order + rest
    try:
        frame = await asyncio.to_thread(sheet, [raw for _, raw in first])
    except Exception:
        return order + rest
    said = await _ask(provider, PICK_PROMPT.format(asked=asked, of=of, count=len(first)), frame, 24, PICK_S)
    best = list(dict.fromkeys(int(n) - 1 for n in re.findall(r"\b[1-9]\b", said)))
    good = [order[i] for i in best if i < len(order)]
    return good or order + rest


async def checked(best: list[Photo], of: str, provider=None, asked: str = "", wanted: int = 8) -> tuple[list[Photo], list[Photo]]:
    """(those of the next few that load and show it, those not looked at yet)."""
    async with httpx.AsyncClient(timeout=CHECK_S, follow_redirects=False) as client:
        came = await asyncio.gather(*(loads(client, p) for p in best[:wanted]))
    return await picked(provider, asked or f"Show me a photo of {of}", of, [(p, raw) for p, raw in zip(best, came, strict=False) if raw]), best[wanted:]


async def find(of: str, page_source: Callable, provider=None, asked: str = "", wanted: int = 8) -> tuple[list[Photo], list[Photo]]:
    """Photos of it that can be shown, best first, and those left for "another one"; none when there are none or the page asks
    for a robot check (left alone)."""
    try:
        async with asyncio.timeout(SEARCH_S):
            got = await page_source(PAGE + quote_plus(of))
    except TimeoutError:
        got = None
    if not got:
        return [], []
    page_html, url = got
    best = ranked(photos(page_html), of)
    if not best or lookup.refused(page_html, url, " ".join(p.title for p in best)):
        return [], []
    return await checked(best, of, provider, asked, wanted)


def written(caption: str, shown: list[Photo]) -> str:
    """The answer for the bubble: the pictures, and what they show under them."""
    alt = lambda p: re.sub(r"[\[\]()\\!]", " ", p.title)[:120].strip()  # noqa: E731 - a title is a stranger's text
    return "\n".join([caption, *(f"![{alt(p)}]({p.address.replace('(', '%28').replace(')', '%29')})" for p in shown)])
