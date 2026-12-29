"""Which search engine a search on the screen goes to: the one that the request names, else the one that the user chose in the
browser that opens it (the owner, 29 December: DuckDuckGo in Zen and Safari, and every search went to Google).

The code writes Google's addresses, and so do the models; `theirs` turns such an address into the user's. The Hidden Lookup
does not come here: it asks Google in a page of its own, for the answer that Google writes above its results (brain/lookup.py).
Only the name of the engine is read from a browser's settings, and nothing is kept or sent. Unknown: Google.
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from .engines import engine
from .websites import ENGINES, engine_of, engine_words, start_page, with_engine

_SUPPORT = Path("~/Library/Application Support").expanduser()
_GECKO = {"zen": "zen", "firefox": "Firefox", "librewolf": "librewolf", "waterfox": "Waterfox", "floorp": "Floorp"}
_CHROMIUM = {
    "arc": ("Arc/User Data", "google"), "google chrome": ("Google/Chrome", "google"), "chrome": ("Google/Chrome", "google"), "helium": ("net.imput.helium", "google"),
    "brave browser": ("BraveSoftware/Brave-Browser", "brave"), "microsoft edge": ("Microsoft Edge", "bing"), "vivaldi": ("Vivaldi", "google"), "chromium": ("Chromium", "google"),
}  # fmt: skip
_KEYS = {"google": "google", "duckduckgo": "duckduckgo", "duck duck go": "duckduckgo", "ddg": "duckduckgo", "bing": "bing", "yahoo": "yahoo", "ecosia": "ecosia", "brave": "brave", "startpage": "startpage", "qwant": "qwant", "kagi": "kagi"}
_E = r"(?P<e{g}>google|duck\s?duck\s?go|bing|yahoo|ecosia|brave\s+search|startpage|qwant|kagi)"
_THE_ENGINE = r"(?:\s+(?:search\s+)?engine|\s+search)?"
# Google's other things: "on Google Maps", "with a Google Pixel"; "on Bing cherries".
_ALONE = _THE_ENGINE + (
    r"(?!\s+(?!(?:images?|pictures?|search|for|and|then|please|now|right|in|instead|about|to|if|real|quick|quickly|by|be|would|could|can|is|you|thanks|thank|rn|asap|today|so|because|as|while|when|look|find|show|regarding)\b)\w"
    r"|\s+(?:is|can|could|would|be)\s+(?!(?:be|you|possible|great|nice|good|fine|awesome|perfect|used|searched)\b)|['\u2019]s\b)"
)
_NOT_ITS_OWN = r"(?!(?:docs?|drive|sheets?|slides?|maps?|classroom|calendar|chrome|meet|photos|translate|earth|forms|keep|gemini|mail|finance|news|pixel|is|was|has|cherries|crosby)\b)"
_NAMED = re.compile(
    "|".join(
        (
            rf"\b(?:on|in|with|using|via|through|from|by|open(?:\s+up)?|go\s+to|pull\s+up|hit\s+up|search(?:ing)?|check(?:ing)?|ask(?:ing)?)\s+(?:the\s+)?{_E.format(g=1)}\b{_ALONE}",
            rf"\b(?:a|the)\s+(?:quick\s+|fast\s+|simple\s+)?{_E.format(g=2)}(?:(?<=search)|\s+search)\b(?!\s+(?:engine\s+)?(?:company|team|market|history|ads?|console|bar)\b)",
            rf"(?:^|\b(?:you|to|please|just|and|then|now|hey|ok|okay|yo|let'?s|quickly)[\s,]+){_E.format(g=3)}(?:\s+search)?\s+(?:for\s+)?{_NOT_ITS_OWN}(?=\w)",
            rf"\b(?:us(?:e|ing)|try|run|query(?:ing)?|scan|brows(?:e|ing)|scour|hit|explor(?:e|ing)|navigat(?:e|ing)|investigat(?:e|ing))\s+{_E.format(g=4)}{_THE_ENGINE}(?=[\s,]+(?:to|for|and|regarding|about)\b|[\s.!?]*$)",
            rf",\s*(?:(?:use|try|with|on)\s+)?{_E.format(g=5)}(?:\s+(?:it|them|that|this))?[\s.!?]*$",
            rf"^\W*{_E.format(g=6)}\s*[,:]",
            rf"\b{_E.format(g=7)}\s+be\s+used\b",
        )
    ),
    re.I,
)
_LEFT = rf"(?:google|duck\s?duck\s?go|bing|yahoo|ecosia|brave\s+search|startpage|qwant|kagi){_THE_ENGINE}"
# "Seals using Google", "Google for seals", "seals, Ecosia": the engine is no word to search for.
_IN_THE_WORDS = re.compile(rf"^{_LEFT}\s+(?:for|about)\s+|(?:[\s,]+(?:on|in|with|(?:by\s+)?using|via|through|from|use|try)\s+(?:the\s+)?|\s*,\s*){_LEFT}$", re.I)


def named(request: str) -> str:
    """The engine that the user said: "look up seals on DuckDuckGo", "google harbor seals"; "" without one."""
    m = _NAMED.search((request or "").replace("\u2019", "'"))
    return _key(next(g for g in m.groups() if g)) if m else ""


def as_google(request: str) -> str:
    """ "Look up seals on DuckDuckGo" with "Google" in its place: the rules for spoken searches know that name, and `theirs`
    puts the search where it was asked for. "Open DuckDuckGo" stays."""
    m = _NAMED.search(request or "")
    if not m or named(request) in ("", "google") or re.match(r"open|go\s+to|pull", m[0], re.I):
        return request
    a, b = next(m.span(n) for n in m.groupdict() if m[n])
    return request[:a] + "Google" + request[b:]


def _key(text: str) -> str:
    """ "DuckDuckGo", "com.duckduckgo", "ddg", "https://duckduckgo.com/?q={searchTerms}"."""
    low = " ".join(str(text or "").lower().split())
    return next((key for word, key in _KEYS.items() if re.search(rf"(?<![a-z]){word}(?![a-z])", low)), "")


def chosen(browser: str = "") -> str:
    """The engine that is set in this browser, or in the one that opens links; "google" when that cannot be read."""
    if sys.platform != "darwin":
        return "google"
    try:
        if not browser:
            from .brain.destination import default_browser  # noqa: PLC0415

            browser = default_browser()
        name = browser.lower().removesuffix(".app").strip()
        kind = engine(name)
        if kind == "gecko":
            return _gecko(next((folder for word, folder in _GECKO.items() if word in name), "")) or "google"
        if kind == "webkit":
            return _webkit(name) or "google"
        folder, usual = _CHROMIUM.get(name, ("", "google"))
        return folder and _chromium(_SUPPORT / folder) or usual
    except Exception:  # a browser that keeps it in another way: never a reason not to search
        return "google"


def _webkit(name: str) -> str:
    from Foundation import CFPreferencesCopyAppValue, NSUserDefaults  # noqa: PLC0415

    if "orion" in name:
        return _key(CFPreferencesCopyAppValue("DefaultSearchEngine", "com.kagi.kagimacOS"))
    web = (NSUserDefaults.standardUserDefaults().objectForKey_("NSPreferredWebServices") or {}).get("NSWebServicesProviderWebSearch") or {}
    return _key(f"{web.get('NSProviderIdentifier')} {web.get('NSDefaultDisplayName')}")


def _gecko(folder: str) -> str:
    """The profile that was used last writes its settings last."""
    used = max((_SUPPORT / folder / "Profiles").glob("*/prefs.js"), key=lambda p: p.stat().st_mtime)
    file = used.with_name("search.json.mozlz4")
    return _gecko_file(file, file.stat().st_mtime_ns) if file.exists() else ""


@lru_cache(maxsize=8)
def _gecko_file(file: Path, _changed: int) -> str:
    kept = json.loads(unpacked(file.read_bytes()))
    about = kept.get("metaData") or {}
    is_set = about.get("defaultEngineId") or about.get("current") or about.get("appDefaultEngineId") or ""
    return _key(next((e.get("_name") for e in kept.get("engines") or [] if is_set in (e.get("id"), e.get("_name"))), is_set))


def _chromium(folder: Path) -> str:
    profile = (json.loads((folder / "Local State").read_text()).get("profile") or {}).get("last_used") or "Default"
    for name in ("Secure Preferences", "Preferences"):
        file = folder / profile / name
        if file.exists() and (key := _chromium_file(file, file.stat().st_mtime_ns)):
            return key
    return ""


@lru_cache(maxsize=8)
def _chromium_file(file: Path, _changed: int) -> str:
    known = (json.loads(file.read_text()).get("default_search_provider_data") or {}).get("template_url_data") or {}
    return _key(f"{known.get('short_name')} {known.get('keyword')}")


def unpacked(data: bytes) -> bytes:
    """Mozilla's own file format: "mozLz40", the size, one block of LZ4."""
    if data[:8] != b"mozLz40\0":
        raise ValueError("not a mozlz4 file")
    block, out, i = data[12:], bytearray(), 0

    def more(n: int) -> int:
        nonlocal i
        while n >= 15:
            n, i = n + block[i], i + 1
            if block[i - 1] != 255:
                break
        return n

    while i < len(block):
        token, i = block[i], i + 1
        size = more(token >> 4)
        out += block[i : i + size]
        i += size
        if i >= len(block):
            break
        back, i = block[i] | block[i + 1] << 8, i + 2
        for _ in range(more(token & 15) + 4):
            out.append(out[-back])
    return bytes(out)


def key_for(request: str, browser: str = "") -> str:
    return named(request) or chosen(browser)


def name_of(address: str) -> str:
    return ENGINES[engine_of(address) or "google"][0]


def name_for(brain) -> str:
    """The engine's name for what the bubble says: "Searching DuckDuckGo for ..."."""
    return ENGINES[getattr(brain, "_engine", lambda: "google")()][0]


def theirs(address: str, request: str, browser: str = "") -> str:
    """A search on Google, or its front page, as the user wants it: `request` is what they said, `browser` where it opens."""
    if engine_of(address) != "google" or not (start_page(address) or "/search?" in address):
        return address
    said = named(request)
    if said and (words := engine_words(address)) and (bare := _IN_THE_WORDS.sub("", words)) and bare != words:
        address = address.replace(f"q={quote_plus(words)}", f"q={quote_plus(bare)}")
    return with_engine(address, said or chosen(browser))
