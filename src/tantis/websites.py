"""Websites that people name like apps: "open YouTube", "go on Reddit".

Read only after the client found no app or folder by that name, so an
installed app always wins. Left out on purpose: names that are short for an
app ("Teams", "Outlook", "Word"), which Spotlight finds.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, quote_plus, urlsplit

from .about_page import page_about
from .open_links import instant_link

_SITES = {
    "youtube": "www.youtube.com",
    "youtube music": "music.youtube.com",
    "youtube studio": "studio.youtube.com",
    "google": "www.google.com",
    "google search": "www.google.com",
    "gmail": "mail.google.com",
    "google mail": "mail.google.com",
    "google docs": "docs.google.com/document",
    "google sheets": "docs.google.com/spreadsheets",
    "google slides": "docs.google.com/presentation",
    "google drive": "drive.google.com",
    "google calendar": "calendar.google.com",
    "google maps": "maps.google.com",
    "google photos": "photos.google.com",
    "google translate": "translate.google.com",
    "google classroom": "classroom.google.com",
    "google meet": "meet.google.com",
    "google news": "news.google.com",
    "google gemini": "gemini.google.com",
    "gemini": "gemini.google.com",
    "chatgpt": "chatgpt.com",
    "claude": "claude.ai",
    "perplexity": "www.perplexity.ai",
    "reddit": "www.reddit.com",
    "instagram": "www.instagram.com",
    "facebook": "www.facebook.com",
    "tiktok": "www.tiktok.com",
    "twitter": "x.com",
    "x": "x.com",
    "threads": "www.threads.net",
    "bluesky": "bsky.app",
    "snapchat": "web.snapchat.com",
    "pinterest": "www.pinterest.com",
    "linkedin": "www.linkedin.com",
    "tumblr": "www.tumblr.com",
    "twitch": "www.twitch.tv",
    "netflix": "www.netflix.com",
    "hulu": "www.hulu.com",
    "disney plus": "www.disneyplus.com",
    "disney+": "www.disneyplus.com",
    "prime video": "www.primevideo.com",
    "hbo max": "www.max.com",
    "crunchyroll": "www.crunchyroll.com",
    "soundcloud": "soundcloud.com",
    "spotify": "open.spotify.com",
    "amazon": "www.amazon.com",
    "ebay": "www.ebay.com",
    "etsy": "www.etsy.com",
    "walmart": "www.walmart.com",
    "best buy": "www.bestbuy.com",
    "wikipedia": "www.wikipedia.org",
    "github": "github.com",
    "gitlab": "gitlab.com",
    "stack overflow": "stackoverflow.com",
    "stackoverflow": "stackoverflow.com",
    "leetcode": "leetcode.com",
    "wolfram alpha": "www.wolframalpha.com",
    "desmos": "www.desmos.com/calculator",
    "symbolab": "www.symbolab.com",
    "khan academy": "www.khanacademy.org",
    "quizlet": "quizlet.com",
    "duolingo": "www.duolingo.com",
    "canva": "www.canva.com",
    "imdb": "www.imdb.com",
    "yelp": "www.yelp.com",
    "airbnb": "www.airbnb.com",
    "paypal": "www.paypal.com",
    "craigslist": "www.craigslist.org",
    "espn": "www.espn.com",
    "boilerexams": "boilerexams.com",
    "boiler exams": "boilerexams.com",
}


def known_site(name: str) -> bool:
    """A name on the list above, or one written as an address."""
    key = re.sub(r"^(?:the|my)\s+", "", " ".join(name.lower().split()))
    return key in _SITES or re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|edu|gov|io|tv|ai|dev|app)", key) is not None


def website(name: str) -> str | None:
    """The address for a site's name ("YouTube", "youtube.com", "the Reddit website"), or None."""
    name = " ".join(name.split())
    if not name or name.startswith(("/", "~")):
        return None
    key = re.sub(r"^(?:the|my)\s+", "", name.lower())
    key = re.sub(r"\s+(?:app|website|web site|site|web ?page|homepage)$", "", key).removesuffix(".app")
    if host := _SITES.get(key):
        return "https://" + host
    link = instant_link(name)
    return link if link and link.startswith("https://") and name.isascii() else None


# Titles that speech hears as capitals ("Super 4 First Contact", "It Follows"):
# there these words are part of the name. 19 December: "First" made a plain
# search on YouTube one for the model.
_IN_A_TITLE = frozenset(
    "first second third last it this these them my your which if when so after before and then play watch open order".split()
)
_ONE_OF_A_LIST = re.compile(
    r"\s+(?:videos?|results?|ones?|links?|posts?|channels?|items?|hits?|few|two|three|\d+)\b", re.I
)


def _asks_for_more(words: str, request: str) -> bool:
    """More to do than the one search, going by its words."""
    spoken = request != request.lower()  # typed all in small letters: no title to see
    for m in _MORE_TO_DO.finditer(words):
        word = m[0]
        if word.lower() in ("first", "second", "third", "last"):
            if not _ONE_OF_A_LIST.match(words, m.end()) and words[m.end() :].strip():
                continue  # "first contact", not "the first video"
        if spoken and word.lower() in _IN_A_TITLE and word[:1].isupper() and not _ONE_OF_A_LIST.match(words, m.end()):
            continue
        return True
    return False


SEARCH_CHARS = 100


# The search engines whose addresses are known: name, host, where it starts, the results and the pictures of some words.
ENGINES = {
    "google": ("Google", r"(?:www\.)?google\.[a-z.]+", "https://www.google.com/", "search?q={}", "search?q={}&udm=2"),
    "duckduckgo": ("DuckDuckGo", r"(?:\w+\.)?duckduckgo\.com", "https://duckduckgo.com/", "?q={}", "?q={}&ia=images&iax=images"),
    "bing": ("Bing", r"(?:www\.)?bing\.com", "https://www.bing.com/", "search?q={}", "images/search?q={}"),
    "yahoo": ("Yahoo", r"(?:\w+\.)?search\.yahoo\.com", "https://search.yahoo.com/", "search?p={}", "search/images?p={}"),
    "ecosia": ("Ecosia", r"(?:www\.)?ecosia\.org", "https://www.ecosia.org/", "search?q={}", "images?q={}"),
    "brave": ("Brave Search", r"search\.brave\.com", "https://search.brave.com/", "search?q={}", "images?q={}"),
    "startpage": ("Startpage", r"(?:www\.)?startpage\.com", "https://www.startpage.com/", "do/search?query={}", "do/search?query={}&cat=images"),
    "qwant": ("Qwant", r"(?:www\.)?qwant\.com", "https://www.qwant.com/", "?q={}", "?q={}&t=images"),
    "kagi": ("Kagi", r"(?:www\.)?kagi\.com", "https://kagi.com/", "search?q={}", "images?q={}"),
}  # fmt: skip


def engine_of(address: str) -> str:
    """The key in ENGINES of the search engine that this address belongs to; "" for every other page, Google Docs too."""
    host = (urlsplit(address).hostname or "").lower()
    return next((key for key, e in ENGINES.items() if re.fullmatch(e[1], host)), "")


def engine_words(address: str) -> str | None:
    """What a search engine was asked in this address; None on its front page and on any other site."""
    if not (key := engine_of(address)):
        return None
    ask = re.search(r"(\w+)=\{\}", ENGINES[key][3])[1]
    return next(iter(parse_qs(urlsplit(address).query).get(ask) or ()), None)


def with_engine(address: str, key: str) -> str:
    """The same search, its pictures or the front page, on another engine. Any other address stays."""
    at = engine_of(address)
    if not at or key not in ENGINES or at == key:
        return address
    words, (_, _, start, search, pictures) = engine_words(address), ENGINES[key]
    if words is None:
        return start if start_page(address) else address  # Google's maps, its settings
    seen = re.search(r"[?&](?:udm=2|tbm=isch|iax=images|cat=images|t=images)(?:&|$)|/images\b", address) is not None
    return start + (pictures if seen else search).format(quote_plus(words))


def google_search(words: str) -> str:
    """The address of a Google search for `words`, short enough for one `open` line.
    20 December: cut at 40 letters, "What is ambient occlusion in computer gr"."""
    said = " ".join(words.split())
    if len(said) > SEARCH_CHARS:
        said = said[: SEARCH_CHARS + 1].rsplit(" ", 1)[0]
    return "https://www.google.com/search?q=" + quote_plus(said[:SEARCH_CHARS])


def picture_search(words: str) -> str:
    return google_search(words) + "&udm=2"


_NAMES = "|".join(re.escape(n) for n in sorted(_SITES, key=len, reverse=True))
_LOOK_UP = re.compile(
    r"\b(?:look(?:ing)?\s+(?:up|for)|look-?up|search(?:\s+up)?)\s+"
    rf"(?:(?:(?:on\s+)?(?:{_NAMES})\s+)?for\s+)?(.+?)"
    rf"(?:\s+(?:on|in)\s+(?:{_NAMES}))?[\s.!?]*$",
    re.I | re.S,
)


_NAMED = re.compile(rf"\b(?:{'|'.join(re.escape(n) for n in _SITES if len(n) > 2 and 'google' not in n)})\b", re.I)


def names_site(text: str) -> bool:
    """A website with its own search, not Google: results there are what a
    request to look something up wants, not a step on the way to an answer."""
    return bool(_NAMED.search(text))


def same_words(a: str, b: str) -> bool:
    a, b = (re.sub(r"\W+", "", x).lower() for x in (a, b))
    return bool(a) and a == b


def search_words(task: str) -> str | None:
    """What a request that ends in a search looks for: "Open youtube, look up
    mrbeast" -> "mrbeast". With more to do after it, the words are more than
    anyone types into a search field, so comparing them with what was typed
    tells the two apart."""
    if found := site_search(task):
        return found[1]
    m = _LOOK_UP.search(task)
    return m[1].strip(" \"'\u201c\u201d") if m else None


def searched_in(address: str) -> str | None:
    """The words in a website's own results address. Not Google's or another
    search engine's: such a search is often only the way to an answer."""
    parts = urlsplit(address)
    if re.search(r"(?:^|\.)google\.", parts.hostname or "") or engine_of(address):
        return None
    query = parse_qs(parts.query)
    return next((query[k][0] for k in ("search_query", "q", "query", "k", "search") if query.get(k)), None)


def is_results(address: str) -> bool:
    """A page of search results, Google's too."""
    parts = urlsplit(address)
    return bool(
        searched_in(address)
        or engine_words(address)
        or re.search(r"(?:^|\.)(?:google|bing|duckduckgo)\.", parts.hostname or "")
        and parse_qs(parts.query).get("q")
    )


_ENGINE = re.compile(r"(?:^|\.)(?:google|bing|duckduckgo|yahoo|ecosia|startpage|qwant|kagi|yandex|baidu|mojeek|swisscows|dogpile|aol|ask|search\.brave)\.[a-z]{2,3}(?:\.[a-z]{2})?$", re.I)
_ENGINE_PATHS = re.compile(r"/?(?:(?:[a-z]{2,3}/)?(?:do/|sp/|web/)?(?:search|results?|html|lite|web|images|news|videos|maps|settings|preferences|account|advanced_search|webhp|imghp)?/?|(?:y|d)\.js|l/?|aclk|aclick|url|sorry/.*|pagead/.*|ck/a)", re.I)


def of_an_engine(address: str) -> bool:
    """A search engine's own start page, results or settings, or an advertisement on its way: never a page about something.
    28 December: DuckDuckGo's start page ("duckduckgo.com/?t=ffab", the logo over its results) was opened as "a website about"
    a matte box."""
    parts = urlsplit(address)
    if re.search(r"(?:^|\.)(?:googleadservices|doubleclick|googlesyndication|adservice\.google)\.", parts.hostname or "", re.I):
        return True
    return bool(_ENGINE.search(parts.hostname or "") and (_ENGINE_PATHS.fullmatch(parts.path or "/") or is_results(address)))


_START = re.compile(r"/?(?:webhp|imghp)?/?", re.I)
_ITS_OTHER_SITES = re.compile(r"^(?!www\.|search\.|html\.|lite\.|start\.)[\w-]+\.(?:google|bing|duckduckgo|yahoo|yandex|baidu|aol)\.", re.I)  # Docs, Mail, Drive


def start_page(address: str) -> bool:
    """A search engine's front page, with nothing searched for yet."""
    parts = urlsplit(address)
    host = parts.hostname or ""
    return bool(_ENGINE.search(host) and not _ITS_OTHER_SITES.search(host) and _START.fullmatch(parts.path or "/") and not is_results(address))


def searched_from(address: str, words: str) -> str:
    """What typing `words` into the box of that front page opens. Only of the engines whose addresses are known, else Google's."""
    return with_engine(google_search(words), engine_of(address))


def searched_for(address: str) -> str | None:
    """The words in the address of any page of results, Google's too."""
    parts = urlsplit(address)
    if re.search(r"(?:^|\.)google\.", parts.hostname or ""):
        return next(iter(parse_qs(parts.query).get("q") or ()), None)
    return engine_words(address) or searched_in(address)


# Where a site shows the results for the words that follow.
_RESULTS = {
    "youtube.com": "https://www.youtube.com/results?search_query=",
    "reddit.com": "https://www.reddit.com/search/?q=",
    "amazon.com": "https://www.amazon.com/s?k=",
    "wikipedia.org": "https://en.wikipedia.org/w/index.php?search=",
    "github.com": "https://github.com/search?q=",
    "imdb.com": "https://www.imdb.com/find/?q=",
}


# Not the dot of a title: "find me Mr. Who's the Boss" opened the results for "Mr".
_SENTENCE_END = re.compile(
    r"(?<!\bmr)(?<!\bmrs)(?<!\bms)(?<!\bdr)(?<!\bst)(?<!\bjr)(?<!\bsr)(?<!\bvs)(?<!\bprof)[.!?]+\s", re.I
)


def results_address(address: str, task: str) -> str | None:
    """The results page to open instead of a site's front page, when all the
    user wants there is one search: "Open youtube, look up mrbeast". Also when
    the search is said first and more sentences follow: "Look up Christopher
    Nolan on IMDb. Then open his page and ..."."""
    parts = urlsplit(address)
    page = _RESULTS.get((parts.hostname or "").removeprefix("www."))
    if not page or parts.path.strip("/") or parts.query:
        return None
    for end in _SENTENCE_END.finditer(task):
        if (found := site_search(task[: end.start()])) and found[0].startswith(page):
            return found[0]
    words = search_words(task)
    if not words or len(words) > 60:
        return None
    if re.search(r"\b(?:and|then|after)\b|[,;\n]", words, re.I):
        return None  # perhaps another step, not part of the search
    return page + quote_plus(words)


# A whole request that is one search on a site, however it is said: "Can you
# open up YouTube and then pull up Mr. Beast?", "I have YouTube open. Find me ...".
_SITE = (
    r"(?:the )?(?P<site>you ?tube|reddit|amazon|wikipedia|github|imdb)(?:\.com|\.org)?(?: app| website| site| page)?"
)
_ASK = r"(?:(?:can|could|would|will) you |please |now |just |i want (?:you )?to |i(?:'d| would) like (?:you )?to )*"
_GO = r"(?:open|go (?:on )?to|go on|pull up|bring up|get on|launch|load|head to)(?: up)?"
_FIND = r"(?:look(?:ing)? (?:up|for)|look-?up|search(?: up| for)?|find(?: me)?|pull up|bring up|show me|get me)"
_NEXT = r"[\s,.;!?]*(?:and then |and |then )?"
_SITE_SEARCHES = [
    re.compile(p, re.I)
    for p in (
        rf"{_ASK}{_GO} {_SITE}(?: up)?(?: for me)?{_NEXT}{_ASK}{_FIND} (?P<words>.+)",
        rf"{_ASK}{_FIND} (?P<words>.+?) on {_SITE}",
        rf"{_ASK}(?:search|look on|look through) {_SITE} for (?P<words>.+)",
        rf"(?:on|in) {_SITE},? {_ASK}{_FIND} (?P<words>.+)",
        rf"(?:i have|i've got|i got|i'm on|i am on)\b[^.?!]{{0,20}}?\b{_SITE}\b[^.?!]{{0,40}}[.,!?]+ {_ASK}{_FIND} (?P<words>.+)",
        # No site named: a video is on YouTube. 20 December: "Find me a video about the iPhone" went to the model, 10 turns.
        rf"{_ASK}{_FIND} (?!.*\b(?:i|i've|watched|saw|seen|sent|recorded|filmed|took|yesterday|earlier)\b)(?P<words>(?:a |some )?(?:you ?tube )?(?:videos?|vids?) (?:on|about|of) .+)",  # 20 December: "a YouTube video on ..." too
    )
]
# Words of a longer request, or of one about something on the screen.
_MORE_TO_DO = re.compile(
    r"[,;:\n\"]|\b(?:and|then|after|before|click|play|open|watch|tell|send|comment|subscribe|which|if|when|so|it|this|these"
    r"|them|my|your|first|second|third|last|instead|summari[sz]e|explain|cart|buy|order)\b",
    re.I,
)


# "... but don't play it": the results are all the user wants.
_NOT_PLAYED = re.compile(
    r"[\s,.;]*(?:(?:but|and|just)\s+)?(?:please\s+)?(?:don'?t|do\s+not|no\s+need\s+to|without)\s+(?:play(?:ing)?|start(?:ing)?|open(?:ing)?)(?:\s+(?:it|them|one|any|that|the\s+videos?|anything))?(?:\s+yet)?$",
    re.I,
)
_ONE_VIDEO = re.compile(r"\b(?:a|an|one|the|another)\s+(?:[\w'-]+\s+){0,3}?(?:video|vid|clip)\b", re.I)
_MANY_VIDEOS = re.compile(r"\b(?:videos|vids|clips)\b", re.I)


def plays_one(request: str) -> bool:
    """One video is asked for, so it is played: "pull up a video about ...". Not
    "videos", and not when the user says not to play it (the owner, 20 December)."""
    said = " ".join(request.replace("\u2019", "'").split()).rstrip(" .!?")
    return bool(_ONE_VIDEO.search(said)) and not _MANY_VIDEOS.search(said) and not _NOT_PLAYED.search(said)


# "J. Cole", "vol. 2" and the like: not the end of a sentence.
_NEW_SENTENCE = re.compile(r"(?<!\bvol)(?<!\bfeat)(?<!\bpt)(?<!\bep)(?<!\bno)(?<!\betc)(?<!\binc)(?<!\bsgt)(?<!\bcapt)(?<!\bgen)(?<=[a-z0-9]{2})\.\s+[A-Z]")


def next_sentence(words: str) -> bool:
    """ "cat videos. Turn on the captions": more than the words to look for (23 December)."""
    return any(_SENTENCE_END.match(words, m.start()) for m in _NEW_SENTENCE.finditer(words))


def site_search(request: str) -> tuple[str, str] | None:
    """(address of the results, the words) when all of `request` is one search
    on a website that has a results address. None when unsure: the model reads it."""
    text = " ".join(request.replace("\u2019", "'").split()).rstrip(" .!?")
    text = re.sub(r",? (?:please|for me)$", "", text, flags=re.I)
    text = _NOT_PLAYED.sub("", text)
    if page_about(text):
        return None  # "find an article about X on Wikipedia": one page of it, not its list of results (26 December)
    m = next((m for p in _SITE_SEARCHES if len(text) <= 200 and (m := p.fullmatch(text))), None)
    if m is None:
        return None
    named = m.groupdict().get("site") or "youtube"
    site = named.lower().replace(" ", "")
    words = re.sub(rf" (?:on|in) (?:the )?(?:{named}|there)$", "", m["words"], flags=re.I)
    words = " ".join(re.sub(r"[?!]", " ", words).split())  # speech: "Mr. Beast? New video"
    words = re.sub(
        r"^(?:for |(?:a |some |the )?(?:you ?tube )?(?:videos?|posts?) (?:of|on|about|by|from) )", "", words, flags=re.I
    )
    words = re.sub(r"^an? ", "", words, flags=re.I)
    if re.search(r"\bshow me how\b", text, re.I) or re.match(r"the (?:bug|error|mistake|problem|code)\b", words, re.I):
        return None  # to be told or shown, not a search
    if not words or next_sentence(words) or len(words) > 60 or len(words.split()) > 9 or _asks_for_more(words, text):
        return None
    if (
        words.lower().replace(" ", "") == site
        or re.match(r"(?:out\b|how\b|what\b|who\b|when\b|where\b|why\b|which\b|if\b|whether\b|me how\b)", words, re.I)
        and site != "youtube"
    ):
        return None  # "find out how many awards he has on IMDb": a question
    page = next(page for host, page in _RESULTS.items() if host.startswith(site + "."))
    return page + quote_plus(words), words
