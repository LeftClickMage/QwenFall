""" "A summary of the ProMaster series of Citizen watches, and a photo of each watch along with its name and price. In Word."

27 December: no rule read that, and the 4B made up four watches with their prices. Now:

  ProductSteps      on the screen: Google's page for it; of the results the maker's own list comes first, and opens
  read_list(...)    that list: name, number, price, photo and details of each, from the data that the page itself carries
  finish(...)       a document: the summary, then all of them with their photos, where destination.py says

Everything about a product is copied from the page by code. A model writes only the summary, from a sheet of facts, and a
sentence with a number or a name that is not on the sheet is left out. Nothing found: that is said, and nothing is made up.
The page is asked for like any visitor does, without cookies or an account. A site that refuses is left alone: the next one.
"""

from __future__ import annotations

import asyncio
import html
import inspect
import ipaddress
import json
import re
import socket
import subprocess
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx
from PIL import Image

from .. import documents, fronting, search_engine
from ..commands import quote
from ..product_asks import ProductAsk
from ..providers.base import Message
from ..websites import google_search, is_results
from . import destination, text_lists
from . import sources as web
from .research_paper import PaperError, _numbers, new_note
from .stages import Stages

PRODUCTS_S = 420.0  # the whole task
MOST = 200  # products in one document
SITES = 6  # results that are tried
PAGE_BYTES, PHOTO_BYTES = 12_000_000, 6_000_000
AT_ONCE = 6  # photos
LISTS = 3  # pages with a list, of which the longest is taken when none is the official one
FEW = 5  # entries: less is no list of the maker's, but some examples
ANSWER = 3300  # characters in the bubble
PHOTO = 420  # pixels, the longer side: sharp on paper at two inches
AGENT = "Mozilla/5.0 (compatible; page-reader)"


@dataclass
class Product:
    name: str
    price: float = 0.0  # 0: the page has none
    was: float = 0.0  # before a sale
    currency: str = ""  # "USD"; "" when the shop does not say
    number: str = ""  # the maker's: "BN0260-54L"
    photo: str = ""
    url: str = ""
    facts: dict[str, str] = field(default_factory=dict)  # "case width": "41 mm"
    picture: bytes = b""
    said: str = ""  # its price as a page's text has it: "$110.00"

    @property
    def cost(self) -> str:
        return self.said or (money(self.price, self.currency) if self.price else "")

    @property
    def details(self) -> list[str]:
        """For the line under its price: "Blue dial", "41 mm"."""
        return list(dict.fromkeys(f"{v} dial" if k == "dial" else f"water resistant to {v}" if k == "water resistance" else v for k, v in self.facts.items()))


@dataclass
class Listing:
    url: str
    title: str
    about: str  # what the page says of itself
    products: list[Product]
    total: int = 0  # as the page says; more than there are products: not all could be read
    priced: bool = True  # from a shop's own data
    note: str = ""  # what the user has to know of it: it may not be all of them

    @property
    def host(self) -> str:
        return (urlsplit(self.url).hostname or "").removeprefix("www.")


# ------------------------------------------------------------------ the data in a page
_MONEY = re.compile(r"\d[\d,]*(?:\.\d+)?")
_SIGNS = {"USD": "$", "EUR": "\u20ac", "GBP": "\u00a3", "JPY": "\u00a5", "CAD": "CA$", "AUD": "A$"}


def _amount(value) -> float:
    if isinstance(value, bool) or value is None:
        return 0.0
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        return float(m[0].replace(",", "")) if (m := _MONEY.search(value)) and len(_MONEY.findall(value)) == 1 else 0.0
    if isinstance(value, list):
        return _amount(value[0]) if value else 0.0
    if isinstance(value, dict):
        for key in ("sale", "current", "currentPrice", "salePrice", "price", "lowPrice", "value", "amount", "min", "regular", "list"):
            if got := _amount(value.get(key)):
                return got
    return 0.0


def _picture(value) -> str:
    if isinstance(value, str):
        return value if re.match(r"(?:https?:)?//|/[^/\s]", value) and " " not in value else ""
    if isinstance(value, list):
        return next(filter(None, map(_picture, value[:4])), "")
    if isinstance(value, dict):
        return next(filter(None, (_picture(value.get(k)) for k in ("link", "url", "src", "contentUrl", "disBaseLink", "href", "original", "large", "medium"))), "")
    return ""


def _first(row: dict, *keys):
    return next((row[k] for k in keys if row.get(k) not in (None, "", [], {})), None)


# What a shop tells of a thing, and what that is. Only what is short and means something by itself.
_DETAILS = (
    ("dialcolor", "dial"), ("color", "color"), ("casewidth", "case width"), ("casediameter", "case width"), ("casematerial", "case"), ("crystalmaterial", "glass"),
    ("movementtechnology", "movement"), ("waterresistance", "water resistance"), ("material", "material"), ("size", "size"), ("capacity", "capacity"), ("weight", "weight"),
)  # fmt: skip


def _told(row: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    seen: dict = {}
    for source in (row, row.get("representedProduct") if isinstance(row.get("representedProduct"), dict) else {}):
        seen |= {re.sub(r"^c_|[^a-z]", "", k.lower() if not k.startswith("c_") else k[2:].lower()): v for k, v in source.items()}
    for key, label in _DETAILS:
        value = seen.get(key)
        if not isinstance(value, str | int | float) or isinstance(value, bool):
            continue
        said = " ".join(str(value).split())
        if key == "waterresistance":
            said = re.sub(r"\s*[/\[(].*$", "", said)  # "200M/20Bar [Scuba Diving]"
            said = re.sub(r"^WR\s?(\d+)$|(?<=\d)\s*M$", lambda m: f"{m[1] or ''} m", said)
        if not said or len(said) > 32 or said.lower() in ("none", "n/a", "false", "true", "0"):
            continue
        out.setdefault(label, f"{said} mm" if label == "case width" and re.fullmatch(r"\d{1,2}(?:\.\d+)?", said) else said)
    return out


def _currency(row: dict, offers: dict) -> str:
    """As the entry has it, also beside the amount ({"amount": "125.0", "currencyCode": "GBP"}); "" when it says none."""
    for source in (row, offers, *(row[k] for k in ("price", "prices", "priceInfo", "pricing") if isinstance(row.get(k), dict))):
        said = _first(source, "currency", "priceCurrency", "currencyCode", "currency_code")
        if isinstance(said, str) and re.fullmatch(r"[A-Za-z]{3}", said):
            return said.upper()
    return ""


def _of_page(page: str) -> str:
    """The currency of a page that names a single one."""
    said = {m.upper() for m in re.findall(r"(?:priceCurrency|currency(?:_?Code)?|price:currency)[\"'\\]*\s*(?:[:=]|content=)\s*(?:content=)?[\"'\\]*([A-Za-z]{3})\b[\"'\\]", page)}
    return said.pop() if len(said) == 1 else ""


def _in_cents(row: dict, photo: str) -> bool:
    """Shopify's own data of a product counts cents, as a whole number: 12500 is 125.00."""
    first = row["variants"][0] if isinstance(row.get("variants"), list) and row["variants"] and isinstance(row["variants"][0], dict) else {}
    said = _first(row, "price") or first.get("price")
    return isinstance(said, int) and ("cdn.shopify.com" in photo or "/cdn/shop/" in photo)


def as_product(row: dict, page: str) -> Product | None:
    """One entry of a shop's data; None when it has no name or no price."""
    if isinstance(row.get("item"), dict) and not row.get("price"):
        row = row["item"]  # schema.org: a ListItem
    name = _first(row, "productName", "displayName", "name", "title")
    offers = row.get("offers")
    offers = offers[0] if isinstance(offers, list) and offers else offers if isinstance(offers, dict) else {}
    listed = _amount(_first(row, "price", "salePrice", "currentPrice", "prices", "pricing", "priceInfo")) or _amount(offers.get("price") or offers.get("lowPrice"))
    if not listed and isinstance(row.get("variants"), list) and row["variants"] and isinstance(row["variants"][0], dict):
        listed = _amount(row["variants"][0].get("price"))
    if not isinstance(name, str) or not re.search(r"\w{2}", name) or len(name) > 160 or not 0 < listed < 1e7:
        return None
    price, was = listed, _amount(_first(row, "compareAtPrice", "listPrice", "originalPrice", "regularPrice", "compare_at_price"))
    for deal in row.get("productPromotions") or []:
        if isinstance(deal, dict) and 0 < (less := _amount(deal.get("promotionalPrice"))) < price:
            price, was = less, listed
    number = _first(row, "productId", "sku", "mpn", "modelNumber", "productID", "partNumber")
    url = _first(row, "url", "productUrl", "canonicalUrl", "link", "pdpUrl")
    photo = _picture(_first(row, "image", "images", "imageUrl", "thumbnail", "featuredImage", "featured_image", "primaryImage", "media"))
    if _in_cents(row, photo):
        price, was = price / 100, was / 100
    return Product(
        " ".join(html.unescape(name).split()), price, was if was > price else 0.0,
        _currency(row, offers),
        str(number) if number is not None and re.fullmatch(r"[\w./-]{3,24}", str(number)) else "",
        urljoin(page, photo) if photo else "", urljoin(page, url) if isinstance(url, str) else "", _told(row),
    )  # fmt: skip


def _lists(data, depth: int = 0):
    """Every list of entries in a page's data, with what stands beside it ("total": 62)."""
    if depth > 14:
        return
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and sum(isinstance(x, dict) for x in value) >= 2:
                yield value, data
            yield from _lists(value, depth + 1)
    elif isinstance(data, list):
        for value in data[:400]:
            yield from _lists(value, depth + 1)


def _data(page: str):
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", page, re.S | re.I):
        text = m[2].strip()
        if "json" not in m[1].lower():
            found = re.match(r"(?:window|self)(?:\.\w+|\[[\"']\w+[\"']\])\s*=\s*(?=[\[{])", text)
            if found is None:
                continue
            text = text[found.end() :]
        if len(text) < 60 or text[0] not in "[{":
            continue
        try:
            yield json.JSONDecoder().raw_decode(text)[0]
        except (ValueError, RecursionError):
            continue


def products_in(page: str, url: str) -> tuple[list[Product], int, int]:
    """(the products of the page's biggest list, how many there are in all as it says, the number of the first)."""
    best, total, start = [], 0, 0
    for data in _data(page):
        for rows, beside in _lists({"": data}):
            got = list({(p.name, p.number, p.photo): p for row in rows if isinstance(row, dict) and (p := as_product(row, url))}.values())
            # A menu or a row of "you may also like" is smaller; photos tell goods from ways to ship them.
            if sum(bool(p.photo) for p in got) * 2 >= len(got) and len(got) > len(best):
                says = _first(beside, "total", "totalCount", "totalResults", "numberOfItems", "count")
                best, total, start = got, says if isinstance(says, int) else 0, beside.get("offset") if isinstance(beside.get("offset"), int) else 0
    if any(not p.currency for p in best):
        of_page = _of_page(page)
        for p in best:
            p.currency = p.currency or of_page
    return best, max(total, len(best)), start


# ------------------------------------------------------------------ from the web
def public(url: str) -> bool:
    """An address on the open internet: never this Mac or the network at home, whatever a page links to."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in (None, 443):
        return False
    try:
        found = {row[4][0] for row in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        return False
    return bool(found) and all(_open_internet(ipaddress.ip_address(a.split("%")[0])) for a in found)


_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _open_internet(a: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if a.version == 6 and a in _NAT64:  # an IPv4 address written as IPv6, which counts as one of the open internet
        a = ipaddress.ip_address(a.packed[-4:])
    return a.is_global and not a.is_multicast


def web_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=8.0), headers={"User-Agent": AGENT, "Accept-Language": "en-US,en;q=0.8"})


async def fetch(client: httpx.AsyncClient, url: str, most: int) -> tuple[bytes, str]:
    """(what is there, its last address); b"" when the site refuses, sends too much, or is no public one."""
    for _ in range(5):
        if not await asyncio.to_thread(public, url):
            return b"", url
        try:
            async with client.stream("GET", url) as reply:
                if reply.is_redirect:
                    url = urljoin(url, reply.headers.get("location", ""))
                    continue
                if reply.status_code != 200:
                    return b"", url
                out = b""
                async for piece in reply.aiter_bytes():
                    out += piece
                    if len(out) > most:
                        return b"", url
                return out, url
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            return b"", url
    return b"", url


async def _allowed(client: httpx.AsyncClient, url: str) -> bool:
    """As the site's robots.txt has it; a site without one allows it."""
    parts = urlsplit(url)
    said, _ = await fetch(client, f"{parts.scheme}://{parts.netloc}/robots.txt", 500_000)
    rules = RobotFileParser()
    rules.parse(said.decode("utf-8", "replace").splitlines())
    return not said or rules.can_fetch(AGENT, url)


_GENERIC = set(
    "the a an of and or for by from in on with all any every each new latest best top series line lineup collection range model models product products item items current brand made make makes"
    " their its his her they sell sells selling us usa official website site store shop online list catalog catalogue".split()
)


def _key(word: str) -> str:
    w = re.sub(r"[^a-z0-9]", "", word.lower())
    if re.search(r"(?:ch|sh|ss|x)es$", w):
        return w[:-2]  # watches
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def keys(subject: str, host: str = "") -> list[str]:
    """The words that a product or its list has to have: without "series", and without the maker on the maker's own site."""
    words = [_key(w) for w in re.findall(r"[^\W_]+(?:['\u2019-][^\W_]+)*", subject) if w.lower() not in _GENERIC]
    site = re.sub(r"[^a-z0-9]", "", host.rsplit(".", 1)[0])
    return list(dict.fromkeys(w for w in words if len(w) > 1 and not (len(w) > 3 and w in site)))


def fitting(got: Listing, subject: str) -> list[Product]:
    """Those that are asked for: all of a list that is about them, else the ones that say so themselves."""
    want = keys(subject, got.host)
    head = re.sub(r"[^a-z0-9 ]", "", f"{got.title} {urlsplit(got.url).path.replace('/', ' ').replace('-', ' ')}".lower())
    flat = head.replace(" ", "")
    if all(w in flat for w in want):
        return got.products
    plain = {id(p): re.sub(r"[^a-z0-9]", "", f"{p.name} {p.number} {' '.join(p.details)}".lower()) for p in got.products}
    left = [w for w in want if w not in flat]
    return [p for p in got.products if all(w in plain[id(p)] for w in left)]


def _said(page: str, rx: str) -> str:
    m = re.search(rx, page, re.I | re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m[1])).split()) if m else ""


def _own_words(page: str, subject: str, host: str) -> str:
    """What the page says of them in whole sentences; else its description for search engines."""
    want, out = keys(subject, host), []
    body = re.sub(r"<(script|style|noscript|nav|footer|svg)\b.*?</\1>", " ", page, flags=re.S | re.I)
    for piece in re.split(r"</?(?:p|div|li|h\d|section|article|br|td|a|button|ul|header)\b[^>]*>", body, flags=re.I):
        said = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", piece)).split())
        flat = re.sub(r"[^a-z0-9]", "", said.lower())
        if 60 <= len(said) <= 700 and re.search(r"[.!?]$", said) and want and all(w in flat for w in want) and said not in out:
            out.append(said)
    if out:
        return " ".join(out)[:1600].rsplit(". ", 1)[0].rstrip(".") + "."
    return next(filter(None, (_said(page, rx) for rx in (r"<meta\b[^>]*\bname=\"description\"[^>]*\bcontent=\"([^\"]{20,600})\"", r"<meta\b[^>]*\bcontent=\"([^\"]{20,600})\"[^>]*\bname=\"description\""))), "")


async def _one_page(client: httpx.AsyncClient, url: str, subject: str) -> tuple[Listing | None, str]:
    raw, url = await fetch(client, url, PAGE_BYTES)
    if not raw:
        return None, ""
    page = raw.decode("utf-8", "replace")
    found, total, _ = await asyncio.to_thread(products_in, page, url)
    about = await asyncio.to_thread(_own_words, page, subject, (urlsplit(url).hostname or "").removeprefix("www."))
    return Listing(url, _said(page, r"<title[^>]*>(.*?)</title>"), about, found, total), page


def _nearer(page: str, url: str, subject: str) -> str:
    """The link on a maker's page to the list that is meant: "/collection/promaster"."""
    host = urlsplit(url).hostname or ""
    want, best = keys(subject, host.removeprefix("www.")), (0, 0, "")
    for m in re.finditer(r"<a\b[^>]*\bhref=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", page, re.S | re.I):
        to = urljoin(url, html.unescape(m[1]))
        if urlsplit(to).hostname != host or to.rstrip("/") == url.rstrip("/"):
            continue
        said = re.sub(r"[^a-z0-9]", "", (urlsplit(to).path + re.sub(r"<[^>]+>", " ", m[2])).lower())
        score = sum(w in said for w in want)
        best = max(best, (score, -len(to), to))
    return best[2] if want and best[0] == len(want) else ""


async def read_list(client: httpx.AsyncClient, url: str, subject: str) -> Listing | None:
    """The products on this page that are asked for, over all its pages; None when it has fewer than two."""
    if not await _allowed(client, url):
        return None
    got, page = await _one_page(client, url, subject)
    if got is None:
        return None
    if len(fitting(got, subject)) < 2:
        nearer = _nearer(page, got.url, subject)
        if not nearer or not await _allowed(client, nearer) or (got := (await _one_page(client, nearer, subject))[0]) is None:
            return None
    parts = urlsplit(got.url)
    while len(got.products) < min(got.total, MOST):  # "?offset=48": a site that takes no such thing sends the first ones again
        query = [(k, v) for k, v in parse_qsl(parts.query) if k != "offset"] + [("offset", str(len(got.products)))]
        more = (await _one_page(client, urlunsplit(parts._replace(query=urlencode(query))), subject))[0]
        have = {(p.name, p.number, p.photo) for p in got.products}
        new = [p for p in (more.products if more else []) if (p.name, p.number, p.photo) not in have]
        if not new:
            break
        got.products += new
    whole = len(got.products)
    got.products = fitting(got, subject)[:MOST]
    if len(got.products) < whole:
        got.total = len(got.products)  # of a longer list, those that were asked for
    return got if len(got.products) >= 2 else None


def _small(url: str) -> str:
    """The same photo in a size for paper, where the site is known to offer it: one of these had 3 MB, and there were 62."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if host.endswith(".widen.net") and re.fullmatch(r"/content/\w+(?:/\w+)?/?", parts.path):
        return urlunsplit(parts._replace(path="/".join(parts.path.split("/")[:3]) + "/jpeg", query=f"w={PHOTO}"))
    if host == "images.ctfassets.net":
        return urlunsplit(parts._replace(query=urlencode({"w": PHOTO, "fm": "jpg", "bg": "rgb:ffffff"})))
    if host == "cdn.shopify.com" or "/cdn/shop/" in parts.path:
        return urlunsplit(parts._replace(query=urlencode([*((k, v) for k, v in parse_qsl(parts.query) if k != "width"), ("width", str(PHOTO))])))
    return url


def as_jpeg(raw: bytes) -> bytes:
    """On white, no larger than it is printed; b"" for what is no picture."""
    try:
        img = Image.open(BytesIO(raw))
        img.draft("RGB", (PHOTO * 2, PHOTO * 2))
        img.thumbnail((PHOTO, PHOTO))
        img = img.convert("RGBA")
        white = Image.new("RGB", img.size, "white")
        white.paste(img, mask=img.getchannel("A"))
        # Without the white around it, all of them come out in one size.
        grey = white.convert("L").point(lambda v: 0 if v > 246 else 255)
        if (box := grey.getbbox()) and (box[2] - box[0]) * (box[3] - box[1]) * 4 > white.width * white.height:
            white = white.crop((max(0, box[0] - 4), max(0, box[1] - 4), min(white.width, box[2] + 4), min(white.height, box[3] + 4)))
        out = BytesIO()
        white.save(out, "JPEG", quality=86)
        return out.getvalue()
    except Exception:
        return b""


async def add_photos(client: httpx.AsyncClient, products: list[Product], stopping: Callable[[], bool]) -> int:
    """How many got their photo."""
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(p: Product) -> None:
        async with gate:
            if p.photo and not stopping():
                raw, _ = await fetch(client, _small(p.photo), PHOTO_BYTES)
                p.picture = await asyncio.to_thread(as_jpeg, raw) if raw else b""

    await asyncio.gather(*(one(p) for p in products))
    return sum(bool(p.picture) for p in products)


# ------------------------------------------------------------------ the words
def money(amount: float, currency: str) -> str:
    """Without a sign when the shop does not say which money it is."""
    said = f"{amount:,.0f}" if amount == int(amount) else f"{amount:,.2f}"
    return f"{_SIGNS[currency]}{said}" if currency in _SIGNS else f"{said} {currency}".strip()


def chosen(ask: ProductAsk, products: list[Product]) -> list[Product]:
    """In the shop's order, with those of one name together."""
    left = [p for p in products if not ask.under or p.price <= ask.under]
    first = {}
    for i, p in enumerate(left):
        first.setdefault(p.name.lower(), i)
    left = sorted(left, key=lambda p: first[p.name.lower()]) if not ask.most else left[: ask.most]
    return left


def _ends(got: Listing) -> tuple[Product, Product] | None:
    """The cheapest and the dearest, when all of them have a price."""
    if not got.products or not all(p.price for p in got.products):
        return None
    return min(got.products, key=lambda p: p.price), max(got.products, key=lambda p: p.price)


def fact_sheet(got: Listing) -> str:
    """What the summary may be written from."""
    names: dict[str, list[Product]] = {}
    for p in got.products:
        names.setdefault(p.name, []).append(p)
    rows = [f"{len(got.products)} entries with {len(names)} different names on {got.host}."]
    if ends := _ends(got):
        rows.append(f"Lowest price: {ends[0].cost} ({ends[0].name}). Highest price: {ends[1].cost} ({ends[1].name}).")
    if got.about:
        rows.append(f"The maker's page says: {got.about}")
    for label in dict.fromkeys(k for p in got.products for k in p.facts):
        often = Counter(p.facts[label] for p in got.products if label in p.facts)
        sizes = sorted({float(m[1]) for v in often if (m := re.fullmatch(r"(\d+(?:\.\d+)?) mm", v))})
        kinds = ", ".join(f"{v} ({n})" for v, n in often.most_common(4))
        rows.append(f"{label}: from {sizes[0]:g} mm to {sizes[-1]:g} mm" if len(sizes) > 2 else f"{label}: all {kinds}" if len(often) == 1 else f"{label}, not the same for all: {kinds}")
    for name, them in list(names.items())[:40]:
        prices = sorted(them, key=lambda p: p.price)
        cost = prices[0].cost + (f" to {prices[-1].cost}" if prices[-1].price > prices[0].price else "")
        same = [f"{k} {v}" for k, v in them[0].facts.items() if all(p.facts.get(k) == v for p in them)]
        rows.append("; ".join(x for x in (f"- {name}: {len(them)}" + (f", {cost}" if cost else ""), *same) if x))
    return "\n".join(rows)


SUMMARY = """Write a summary of {subject} for a document, in three short paragraphs of plain text, 130 to 200 words in all, for somebody who does not know them.
First: what they are and what they are made for. Second: how they differ, with at most five of the names as examples; the list with every name comes after your text. Third: {cost}what most of them have in common.
Use only the facts below. What is true of some of them is not said of all: name which ones, or say "some". Two kinds of a thing are not explained as if they were one. Add no other number, name, date, history or opinion, and no praise from an advertisement. At most eight numbers in all: say "most" instead of counting. No headings, no lists, no first person.

{facts}"""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+", text.lower()))


def _too_much(s: str, got: Listing) -> bool:
    """ "All of them are Eco-Drive", when 58 of 62 are. Not a sentence on those of one name, or on both kinds that there are."""
    if not re.search(r"\b(?:all|each|every|always|entire|whole|only)\b", s, re.I):
        return False
    flat, names = s.lower(), [set(re.findall(r"[A-Z][^\W_]{2,}", p.name)) for p in got.products]
    one_kind = set().union(*names) - set.intersection(*names) if names else set()
    if one_kind & set(re.findall(r"(?<=\s)[A-Z][^\W_]{2,}", s)):  # "Air", not "in the air"
        return False
    for label in {k for p in got.products for k in p.facts}:
        values = Counter(p.facts[label].lower() for p in got.products if label in p.facts)
        named = [v for v in values if re.search(rf"(?<![\w.]){re.escape(v)}(?!\w)", flat)]
        if named and label not in ("size", "case width") and sum(values[v] for v in named) < sum(values.values()):
            return True
    return False


def borne_out(said: str, facts: str, subject: str, got: Listing) -> tuple[list[str], int]:
    """(its paragraphs without the sentences that have a number or a name that is not among the facts, or that say of all what
    is true of some; how many were left out)."""
    known, there = _numbers(f"{facts} {subject}"), _words(f"{facts} {subject}")
    out, lost = [], 0
    for part in re.split(r"\n\s*\n|\n", said):
        part = re.sub(r"[*_#`]+", "", part).strip()
        keep = []
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\d\"\u201c])", part):
            names = {w.lower() for w in re.findall(r"(?<![.!?]\s)(?<!^)\b[A-Z][^\W\d_]+", s)}
            if s and _numbers(s) <= known and names <= there and not re.search(r"\b(?:I|I'm|as an AI)\b", s) and not _too_much(s, got):
                keep.append(s)
            elif s:
                lost += 1
        if keep:
            out.append(" ".join(keep))
    return out, lost


def plain_summary(subject: str, got: Listing) -> list[str]:
    """Without a model: what the list itself says."""
    ends = _ends(got)
    names = list(dict.fromkeys(p.name for p in got.products))
    said = f"{got.host} lists {len(got.products)} for {subject}."
    if ends:
        said += f" Prices go from {ends[0].cost} ({ends[0].name}) to {ends[1].cost} ({ends[1].name})."
    return [*([got.about] if got.about else []), said, *([f"The names in it: {', '.join(names)}."] if 1 < len(names) <= 40 else [])]


async def summary_of(solver, subject: str, got: Listing) -> list[str]:
    """The better of two, when something had to be left out of the first: that one takes ten seconds."""
    facts, tries = fact_sheet(got), []
    for _ in range(2 if solver is not None else 0):
        said = ""
        try:
            async with asyncio.timeout(90):
                async for chunk in solver.stream([Message("user", SUMMARY.format(subject=subject, facts=facts, cost="what they cost, and " if _ends(got) else ""))], max_tokens=3500):
                    said += chunk
        except Exception:
            break
        said = said.translate({0x2010: "-", 0x2011: "-", 0xA0: " ", 0x202F: " "})  # it writes "Eco-Drive" with a hyphen that no search finds
        good, lost = borne_out(said, facts, subject, got)
        if len(" ".join(good).split()) >= 50:
            tries.append((lost, good))
            if not lost:
                break
    return min(tries, key=lambda t: t[0])[1] if tries else plain_summary(subject, got)


# ------------------------------------------------------------------ the document
def _spread(them: list[Product]) -> str:
    """ "$360 to $550"; "" unless all of them have a price."""
    if not them or not all(p.price for p in them):
        return ""
    low, high = min(them, key=lambda p: p.price), max(them, key=lambda p: p.price)
    return low.cost if low.price == high.price else f"{low.cost} to {high.cost}"


def _value(label: str, value: str) -> str:
    return f"{value} dial" if label == "dial" else f"{value} water resistance" if label == "water resistance" else value


def _groups(products: list[Product]) -> list[tuple[str, list[Product]]]:
    """Those of one name together ("Promaster Dive", 14 times), else those of one maker ("Canon C70", "Canon C80"). One
    group without a name when neither makes the list clearer."""
    n = len(products)

    def by(key: Callable[[Product], str]) -> dict[str, list[Product]]:
        out: dict[str, list[Product]] = {}
        for p in products:
            out.setdefault(key(p), []).append(p)
        return out

    names = by(lambda p: p.name)
    if len(names) == n:
        makers = by(lambda p: p.name.split()[0].lower())
        big = [g for g in makers.values() if len(g) > 1]
        if n < 9 or not 2 <= len(makers) <= n / 2 or sum(map(len, big)) < 0.8 * n:
            return [("", products)]

        def called(g: list[Product]) -> str:
            """What all of their names begin with: "Blackmagic Design"."""
            words = g[0].name.split()
            k = next((k for k in range(len(words)) if any([w.lower() for w in p.name.split()[: k + 1]] != [w.lower() for w in words[: k + 1]] for p in g)), len(words))
            return " ".join(words[: max(1, min(k, len(words) - 1, 2))])

        return [(called(g) if len(g) > 1 else g[0].name.split()[0], g) for g in makers.values()]
    if n < 6 or len(names) == 1:
        return [("", products)]
    alone = [p for g in names.values() if len(g) == 1 for p in g]
    out = [(name, g) for name, g in names.items() if len(g) > 1]
    return [*out, *([("One version each", alone)] if alone else [])]


def _card(p: Product, group: str, same: set[str], room: int = 44) -> documents.Card:
    """What sets this one apart: not the name that stands above all of them, and not what all of them have."""
    name = p.number if p.number and p.name == group else p.name
    lines = [p.number] if p.number and name != p.number else []
    told = [_value(k, v) for k, v in p.facts.items() if k not in same]
    pairs: list[str] = []
    for x in told[:4]:
        if pairs and len(pairs[-1]) + len(x) < room and ", " not in pairs[-1]:
            pairs[-1] += f", {x}"
        else:
            pairs.append(x)
    return documents.Card(name, [*lines, *(x[:1].upper() + x[1:] for x in pairs)], p.cost, money(p.was, p.currency) if p.was else "", p.picture, p.number)


def layout(title: str, summary: list[str], got: Listing, read_on: str) -> documents.Doc:
    """The list in the blocks of the template (documents.py), which says how they look."""
    them = got.products
    count = f"{len(them)}" if got.total <= len(them) else f"{len(them)} of {got.total}"
    groups, names = _groups(them), len({p.name for p in them})
    under = [f"{count} models" if names == len(them) and got.priced else f"{count} versions of {names} models" if names < len(them) else f"{count} in all", _spread(them), got.host]
    blocks: list = [documents.Text(x) for x in summary]
    if got.note:
        blocks.append(documents.Text(got.note, "Note"))
    labels = list(dict.fromkeys(k for p in them for k in p.facts))
    if not any(p.picture for p in them):
        cost, number = any(p.cost for p in them), any(p.number for p in them)
        head = ["Name", *(["Number"] if number else []), *(x[:1].upper() + x[1:] for x in labels[:3]), *(["Price"] if cost else [])]
        rows = [[p.name, *([p.number] if number else []), *(p.facts.get(x, "") for x in labels[:3]), *([p.cost] if cost else [])] for p in them]
        blocks.append(documents.Table(head, rows, (len(head) - 1,) if cost else (), (5, *(3,) * (len(head) - 1))))
        return documents.Doc(title, _dots(under), blocks, f"Source: {got.host}, read on {read_on}.", got.url)
    if names < len(them) and names > 3:
        by_name = {name: [p for p in them if p.name == name] for name in dict.fromkeys(p.name for p in them)}
        wide = "case width" if "case width" in labels else ""
        rows = []
        for name, g in by_name.items():
            sizes = sorted({float(m[1]) for p in g if (m := re.match(r"(\d+(?:\.\d+)?) mm$", p.facts.get(wide, "")))})
            size = "" if not sizes else f"{sizes[0]:g} mm" if len(sizes) == 1 else f"{sizes[0]:g} to {sizes[-1]:g} mm"
            rows.append([name, str(len(g)), *([size] if wide else []), _spread(g)])
        blocks += [documents.Heading("At a glance"), documents.Table(["Name", "Versions", *(["Case width"] if wide else []), "Price"], rows, tuple(range(1, 4 if wide else 3)), (6, 2, *((3,) if wide else ()), 3))]
    shapes = sorted(h / w for p in them if p.picture for w, h in [Image.open(BytesIO(p.picture)).size])
    across = 4 if len(them) >= 8 and shapes[len(shapes) // 2] >= 1 else 3
    if len(groups) == 1:
        blocks.append(documents.Heading(f"All {count}" if got.total <= len(them) else count))
    for name, g in groups:
        same = {k for k in labels if len(g) > 1 and len({p.facts.get(k) for p in g}) == 1 and g[0].facts.get(k)}
        if name:
            size = f"{len(g)} models" if len({p.name for p in g}) == len(g) else f"{len(g)} versions"
            line = _dots([size, _spread(g)])
            for k in labels:
                if k in same and len(more := _dots([line, _value(k, g[0].facts[k])])) < 110:
                    line = more
            blocks.append(documents.Heading(name, line, 2))
        blocks.append(documents.Cards([_card(p, name, same if name else set(), 30 if across > 3 else 44) for p in g], across))
    return documents.Doc(title, _dots(under), blocks, f"Source: {got.host}, read on {read_on}.", got.url)


def _dots(parts: list[str]) -> str:
    return "  \u00b7  ".join(x for x in parts if x)


def title_of(subject: str) -> str:
    said = re.sub(r"^(?:the|all(?: of)?(?: the)?)\s+", "", " ".join(subject.split()), flags=re.I)
    small = {"a", "an", "the", "of", "and", "or", "for", "by", "from", "in", "on", "with", "to", "under"}
    return " ".join(w if i and w in small or w != w.lower() else w[:1].upper() + w[1:] for i, w in enumerate(said.split()))


def _page(title: str, summary: list[str], got: Listing, read_on: str, photos: bool) -> str:
    """The list as a web page. `photos`: a table with them, for Google Docs, which fetches each from the shop. Else a list in
    words, which a note keeps."""
    esc = html.escape
    out = [f"<h1>{esc(title)}</h1>", *(f"<div>{esc(x)}</div>" for x in (*summary, got.note) if x)]
    if photos:
        rows = "".join(
            "<tr><td>" + (f'<img src="{esc(p.photo)}" width="120">' if p.photo.startswith("https://") else "") + f"</td><td>{esc(p.name)}</td><td>{esc(p.number)}</td><td>{esc(p.cost)}</td><td>{esc(', '.join(p.details))}</td></tr>"
            for p in got.products
        )
        out.append(f'<table border="1" style="border-collapse:collapse"><tr><td>Photo</td><td>Name</td><td>Number</td><td>Price</td><td>Details</td></tr>{rows}</table>')
    else:
        out.append("<ul>" + "".join(f"<li>{esc(', '.join(x for x in (p.name, p.number, p.cost, *p.details) if x))}</li>" for p in got.products) + "</ul>")
    out.append(f"<div>Source: {esc(got.host)}, read on {esc(read_on)}. {esc(got.url)}</div>")
    return "".join(out)


def _save(title: str, summary: list[str], got: Listing, read_on: str, folder: Path) -> Path:
    """The document with the photos, in Documents. Never over a file that is there."""
    called = " ".join(re.sub(r"[/\\:*?\"<>|\x00-\x1f]", " ", title).split()).strip(" .")[:80].strip() or "Products"
    for i in range(1, 100):
        path = folder / (f"{called}.docx" if i == 1 else f"{called} {i}.docx")
        try:
            documents.write(layout(title, summary, got, read_on), path, documents.styles_of(folder))
            return path
        except FileExistsError:
            continue
        except OSError:
            raise PaperError("The document is ready, but Tantis may not save it in Documents. Allow it in System Settings > Privacy & Security > Files and Folders.") from None
    raise PaperError(f"Documents has too many files called \u201c{called}\u201d.")


def _size(got: Listing, photos_wanted: bool) -> str:
    """ "62 from citizenwatch.com, with names, prices and photos.", and what is missing of it."""
    there, photos = len(got.products), sum(bool(p.picture) for p in got.products)
    short = f" The page has {got.total}; I could read {there}." if got.total > there else ""
    lost = "" if not photos_wanted or photos == there else f" {there - photos} had no photo that I could get." if photos else " I could get no photos."
    has = ["names", *(k if k.endswith("s") else f"{k}s" for k in list(dict.fromkeys(k for p in got.products for k in p.facts))[:2] if photos == 0 or not got.priced), *(["prices"] if any(p.cost for p in got.products) else []), *(["photos"] if photos else [])]
    size = f"{there} from {got.host}, with {', '.join(has[:-1])} and {has[-1]}.{short}{lost}" if len(has) > 1 else f"{there} from {got.host}.{short}{lost}"
    return size + (f" {got.note}" if got.note else "")


def place(app: str, title: str, summary: list[str], got: Listing, read_on: str, folder: Path | None = None, photos_wanted: bool = True, instead: str | None = None, path: Path | None = None) -> str:
    """Saved in Documents, then opened, or as a note without the photos (destination.py says which); what to tell the user.
    Google Docs is `put`'s. `instead`, `path`: as in research_paper.place. It waits for macOS: call it in a thread."""
    to = destination.choose(app)
    name, bundle, other = to.name, to.bundle, to.instead if instead is None else instead
    path = path or _save(title, summary, got, read_on, folder or Path.home() / "Documents")
    size = _size(got, photos_wanted)
    if name == destination.NOTES:
        if new_note(_page(title, summary, got, read_on, photos=False)):
            has = " with them" if any(p.picture for p in got.products) else ""
            return f"It is in a new note, in words only, and saved in Documents as \u201c{path.name}\u201d{has}: {size}{other}"
        return f"Notes did not take it, so it is saved in Documents as \u201c{path.name}\u201d: {size}{other}"
    try:
        opened = subprocess.run(["/usr/bin/open", *(["-g"] if fronting.in_use() else []), "-b", bundle, str(path)], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        opened = False
    said = name.removeprefix("Microsoft ")
    return f"It is open in {said}, and saved in Documents as \u201c{path.name}\u201d: {size}{other}" if opened else f"It is saved in Documents as \u201c{path.name}\u201d: {size}{other}"


async def put(app: str, title: str, summary: list[str], got: Listing, read_on: str, docs=None, stopping: Callable[[], bool] = lambda: False, folder: Path | None = None, photos_wanted: bool = True) -> str:
    """`place`, and Google Docs too when there are hands for it. The photos there are the shop's own, which Docs may or may not
    take; the file in Documents has them in any case."""
    to = destination.choose(app, docs is not None)
    if to.name != destination.DOCS:
        return await asyncio.to_thread(place, app, title, summary, got, read_on, folder, photos_wanted)
    path = _save(title, summary, got, read_on, folder or Path.home() / "Documents")
    pictured = any(p.picture for p in got.products)
    why = await docs.fill(_page(title, summary, got, read_on, photos=pictured), stopping)
    if stopping():
        return ""
    if not why:
        also = " If a photo is missing in Google Docs, the file has it." if pictured else ""
        return f"It is in a new Google Docs document in your Google account, and saved in Documents as \u201c{path.name}\u201d: {_size(got, photos_wanted)}{also}{to.instead}"
    if destination.asked_for_docs(app):  # it was asked for by name: why not comes first
        return f"{why} {await asyncio.to_thread(place, app, title, summary, got, read_on, folder, photos_wanted, '', path)}"
    return await asyncio.to_thread(place, app, title, summary, got, read_on, folder, photos_wanted, f"{to.instead} {why}", path)


# ------------------------------------------------------------------ on the screen
@dataclass
class ProductWork:
    """Set on the brain (`products`) before the task runs."""

    ask: ProductAsk
    progress: Callable | None = None
    document: bool = True  # else the list is the answer
    model: object = None  # picks the entries out of a page's text
    render: Callable | None = None  # address -> the page as a browser has it once its scripts have run (session.py)
    stage: str = "search"
    got: Listing | None = None
    refused: list[str] = field(default_factory=list)  # sites that had no list that could be read
    docs: object = None  # fills a Google Docs document (destination.py), where that can be done


def in_turn(links: list, subject: str) -> list:
    """The maker's own site first ("citizen" in citizenwatch.com), then the results whose title or address name all of it."""
    words = keys(subject)

    def rank(s) -> tuple:
        site = re.sub(r"[^a-z0-9]", "", s.host.rsplit(".", 1)[0])
        said = re.sub(r"[^a-z0-9]", "", f"{s.title} {s.url}".lower())
        return (not any(len(w) > 3 and w in site for w in words), -sum(w in said for w in words))

    return sorted(links, key=rank)


async def text_list(client: httpx.AsyncClient, url: str, w: ProductWork, stopping: Callable[[], bool], official: bool = True) -> Listing | None:
    """What a page without shop data lists of them (text_lists.py); None when the site refuses or has fewer than two."""
    if not await _allowed(client, url):
        return None
    raw, at = await fetch(client, url, PAGE_BYTES)
    if not raw:
        return None
    source = raw.decode("utf-8", "replace")
    page = await asyncio.to_thread(text_lists.read, source, at)
    if len(page.text) < text_lists.SHELL and w.render is not None and not stopping():
        # 27 December: Netflix's list of cameras is an empty page until its script has run.
        if (made := await w.render(at)) and await asyncio.to_thread(public, made[1]):
            source, at = made
            page = await asyncio.to_thread(text_lists.read, source, at)
    ask, host = w.ask, (urlsplit(at).hostname or "").removeprefix("www.")
    columns = (*ask.also, *(("price",) if ask.price else ()))
    entries = await text_lists.entries_of(w.model, page, ask.subject, columns, stopping, keys(ask.subject), official)
    if len(entries) < 2 or stopping():
        return None
    text_lists.place_photos(entries, page)
    if ask.photo:
        await text_lists.photos_of_their_pages(entries, page, lambda link: fetch(client, link, PAGE_BYTES), stopping)
    money_of = _of_page(source)
    them = []
    for e in entries:
        cost = e.told.pop("price", "")
        them.append(Product(e.name, _amount(cost), currency=money_of, photo=e.photo if ask.photo else "", url=e.link, facts=e.told, said=cost))
    about = await asyncio.to_thread(_own_words, source, ask.subject, host) if ask.summary else ""
    return Listing(at, page.title, about, them, priced=False, total=len(them))


async def look(w: ProductWork, links: list, stopping: Callable[[], bool], tell: Callable) -> None:
    """Sets `w.got`: a shop's own data when prices are wanted, else the best list that a page has as text."""

    def keep(got: Listing) -> bool:
        kept = chosen(w.ask, got.products)
        if len(kept) < len(got.products):
            got.total = len(kept)
        got.products = kept
        return len(kept) > 1

    async with web_client() as client:
        until = time.monotonic() + 90
        for s in in_turn(links, w.ask.subject)[:SITES] if w.ask.price else []:
            if stopping() or time.monotonic() > until:
                break
            await tell(f"Reading {s.host}")
            got = await read_list(client, s.url, w.ask.subject)
            if got is not None and keep(got):
                w.got = got
                return
            w.refused.append(s.host)
        if w.model is None or not links or stopping():
            return
        await tell("Looking through the results")
        read, until = 0, time.monotonic() + 200
        order = (await text_lists.in_order(w.model, w.ask.subject, links))[:SITES]
        for s, official in order:
            if stopping() or read >= LISTS or time.monotonic() > until:
                break
            await tell(f"Reading {s.host}")
            got = await text_list(client, s.url, w, stopping, official)
            if got is None or not keep(got):
                w.refused.append(s.host)
                continue
            read += 1
            if w.got is None or len(got.products) > len(w.got.products):
                w.got = got
            if official and len(got.products) >= FEW:
                w.got = got  # also when somebody else lists more: old ones, or some that do not belong
                return
            closed = [x.host for x, theirs in order if theirs and x.host in w.refused]
            got.note = (f"I could not read {closed[0]}. " if closed else "") + "This is not the maker's own list, so some may be missing."


def as_answer(subject: str, got: Listing) -> str:
    """The list for the bubble."""
    rows = [f"- {p.name}" + (f": {said}" if (said := ", ".join([*p.facts.values(), *([p.cost] if p.cost else [])])) else "") for p in got.products]
    head = f"{len(rows)} {subject[:1].lower() + subject[1:] if subject[:4] in ('The ', 'All ') else subject}, from {got.host}:"
    out, size = [], 0
    for row in rows:
        size += len(row) + 1
        if size > ANSWER:
            out.append(f"... and {len(rows) - len(out)} more. Ask for them in Word to have all of them.")
            break
        out.append(row)
    return "\n".join([head, *out, *([got.note] if got.note else [])])


class ProductSteps(Stages):
    """Part of Steps. It ends with `done` when the list is read; the session makes the document, while the user can go on working."""

    products: ProductWork | None = None

    async def _product_step(self) -> str:
        w = self.products
        if w is None or self.cfg.guide or self.cfg.dry_run or w.stage == "over" or self._stopping():
            return ""
        if w.stage == "search":
            w.stage, self._searched = "results", w.ask.subject
            await self._does(f"Searching {search_engine.name_for(self)} for {w.ask.subject}")
            self._fresh_step()
            return f"open {quote(google_search(w.ask.subject))}"
        if w.stage == "open":
            w.stage = "over"
            if not w.document:
                return f'answer {quote(as_answer(w.ask.subject, w.got))}\ndone "answered"'
            w.docs = destination.google_docs(self)
            await self._hands_off()
            return f"done {quote(f'Read {len(w.got.products)} entries on {w.got.host}')}"
        w.stage = "over"
        if not await self._browser_came():
            return f"say {quote('No browser came to the front, so I could not look for them.')}"
        await self._results_in_front(exact=True)
        links: list = []
        for _ in range(6):  # the links come a moment after the picture
            self._reading = None
            frame = self.ring.newest()
            controls = (await self.whole_page(frame) if self.whole_page is not None else None) or await self._controls_now(frame) or []
            links = [x for x in web.result_links(controls) if not is_results(x.url)]
            if len(links) >= 3 or self._stopping():
                break
            await asyncio.sleep(0.5)
        await look(w, links, self._stopping, self._does)
        self._log("product_list", links=len(links), tried=len(w.refused), products=len(w.got.products) if w.got else 0)
        if self._stopping():
            return ""
        if w.got is None:
            tried = f" ({', '.join(list(dict.fromkeys(w.refused))[:4])})" if w.refused else ""
            so = ", so I made no document" if w.document else ", so I am not giving any from memory"
            return f"say {quote(f'I found no list of {w.ask.subject} that I could read{tried}{so}.')}"
        w.stage = "open"
        self._fresh_step()
        return f"open {quote(w.got.url)}"


async def finish(work: ProductWork, solver, today: date, stopping: Callable[[], bool]) -> str:
    """After the list is read: photos, summary, document; "" when it was stopped."""

    async def tell(words: str) -> None:
        if work.progress is not None and inspect.isawaitable(told := work.progress(words)):
            await told

    got = work.got
    if got is None or not work.document:
        return ""
    if any(p.photo for p in got.products):
        await tell(f"Getting {sum(bool(p.photo) for p in got.products)} photos")

    async def photos() -> None:
        async with web_client() as client:
            await add_photos(client, got.products, stopping)

    async def words() -> list[str]:
        return await summary_of(solver, work.ask.subject, got) if work.ask.summary else []

    writing = asyncio.create_task(words())
    try:
        await photos()
        if work.ask.summary:
            await tell("Writing the summary")
        while not writing.done() and not stopping():
            await asyncio.wait({writing}, timeout=0.2)
        if stopping():
            return ""
        summary = writing.result()
    finally:
        writing.cancel()
        await asyncio.gather(writing, return_exceptions=True)
    to = destination.choose(work.ask.into, work.docs is not None)
    await tell("Putting it into " + ("a new note" if to.name == destination.NOTES else to.short))
    return await put(work.ask.into, title_of(work.ask.subject), summary, got, f"{today:%B} {today.day}, {today.year}", work.docs, stopping, None, work.ask.photo or got.priced)
