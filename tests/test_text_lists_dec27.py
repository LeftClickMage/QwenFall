"""27 December, the owner: "do tests with other websites, like finding all Netflix approved cameras, or finding all iPhones that are
currently supported". Such lists are text, without prices. All pages here are made up, and a scripted model picks from them."""

import asyncio
import re
from types import SimpleNamespace

import httpx
import pytest
from test_products_dec27 import Screen, Web, opened, png

from tantis.brain import products as ps
from tantis.brain import text_lists as tl
from tantis.brain.sources import Source
from tantis.product_asks import ProductAsk, list_ask
from tantis.reword import read_by_a_rule

SITE = "https://studio.example/cameras"
NAMES = ["Velora V1", "Velora V1 Mini", "Harbor 65", "Quill C300 Mk II", "Quill C300 Mk III", "Tern R5 C"]
FILLER = "<p>" + "These cameras were looked at by people who know how pictures are made and what they need. " * 20 + "</p>"
LONG = "".join(f"<p>{i} words about how pictures are made, and what the people who make them think of it all.</p>" for i in range(300))
SUBJECT = "studio approved cameras"


def table(names=NAMES, photo=lambda i: f'<img src="/p/{i}.jpg" alt="camera">'):
    rows = "".join(f"<tr><td><p>{n}</p><p><a href='/guide/{i}'>Camera Guide</a></p></td><td>{photo(i)}</td><td>{4 + i}K</td></tr>" for i, n in enumerate(names))
    return f"<html><head><title>Approved Cameras</title></head><body><nav><a href='/'>Home</a><a>Velora V1</a></nav>{FILLER}<table><tr><th>Camera</th></tr>{rows}</table><footer>Terms</footer></body></html>"


class Picks:
    """Copies the names that it knows out of the page, and `lies` with them."""

    def __init__(self, names=NAMES, lies=(), order="", told=None):
        self.names, self.lies, self.order, self.told, self.asked = names, list(lies), order, told or {}, []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        said = messages[-1].content
        self.asked.append(said)
        if said.startswith("The user wants a complete list"):
            yield self.order
            return
        page = said.split("\n\n", 1)[1]
        there = [n for n in self.names if n in page.splitlines()]
        yield "\n".join([f"- {n}" + (f" | {self.told[n]}" if n in self.told else "") for n in there] + self.lies) or "NONE"


def entries(html=None, model=None, columns=(), url=SITE):
    page = tl.read(html or table(), url)
    return page, asyncio.run(tl.entries_of(model or Picks(), page, SUBJECT, columns, lambda: False, []))


# ------------------------------------------------------------------ the page
def test_the_text_of_a_page():
    page = tl.read(table() + "<script>var a = 'Ghost 9';</script><svg><text>x</text></svg>", SITE)
    texts = [t for t, _ in page.pieces]
    assert page.title == "Approved Cameras" and "Home" not in texts and "Terms" not in texts and "Ghost 9" not in page.text
    assert texts[-3:] == ["Tern R5 C", "Camera Guide", "9K"] and len(page.images) == 6 and page.images[0][2] == "https://studio.example/p/0.jpg"
    assert page.links["cameraguide"] == "https://studio.example/guide/0"


def test_a_menu_that_is_never_closed():
    assert "Tern R5 C" in tl.read(table().replace("</nav>", ""), SITE).text


def test_pictures_that_are_none():
    html = "".join(f"<p>{t}</p>" for t in ('<img src="data:image/gif;base64,R0" data-src="/a.jpg">', '<img src="/logo.png">', '<img src="/x.svg">', '<img src="/i.png" width="16">', '<img srcset="/b.jpg 320w, /c.jpg 640w">'))
    assert [src for _, _, src, _ in tl.read(html, SITE).images] == ["https://studio.example/a.jpg", "https://studio.example/b.jpg"]


@pytest.mark.parametrize("html", ["", "<", "<p", "</p></tr></nav>", "<table><tr><td><img src=/a.jpg", "<!-- x", "<p>&#99999999;</p>", "<nav>" * 500])
def test_broken_pages(html):
    page = tl.read(html, SITE)
    assert tl.checked("a | b", page, ("x",)) == []


# ------------------------------------------------------------------ the entries
def test_only_names_that_are_on_the_page():
    _, got = entries(model=Picks(lies=["Ghost X-300", "- Approved by everyone in 1999", "NONE", "", "|", "x" * 200]))
    assert [e.name for e in got] == NAMES


def test_what_is_said_of_each_stands_near_it():
    parks = {"Moss Park": "Maine", "Fern Park": "Utah", "Dune Park": "Ohio"}
    html = FILLER + "".join(f"<li><a href='/{i}'>{n}</a>, {s}</li>" + "<p>" + f"Text about nothing in particular number {i}. " * 40 + "</p>" for i, (n, s) in enumerate(parks.items()))
    model = Picks(list(parks), told={"Moss Park": "Maine", "Fern Park": "Ohio", "Dune Park": "-"})
    _, got = entries(html, model, ("state",))
    assert [(e.name, e.told) for e in got] == [("Moss Park", {"state": "Maine"}), ("Fern Park", {}), ("Dune Park", {})]  # Ohio is another's
    assert got[1].link == "https://studio.example/1" and "name | state" in model.asked[0]


def test_a_long_page_in_parts():
    html = table(NAMES[:3]) + LONG + table(NAMES[3:])
    model = Picks()
    _, got = entries(html, model)
    assert [e.name for e in got] == NAMES and 1 < len(model.asked) <= tl.PARTS and all(len(a) < tl.PART + 1500 for a in model.asked)


def test_the_time_for_other_pages(monkeypatch):
    model = Picks()
    page = tl.read(table() + LONG * 4, SITE)
    asyncio.run(tl.entries_of(model, page, SUBJECT, (), lambda: False, [], official=False))
    assert len(model.asked) == 2
    asyncio.run(tl.entries_of(model, page, SUBJECT, (), lambda: True, []))
    assert len(model.asked) == 2


def test_no_model_answers():
    class Dead:
        async def stream(self, *a, **k):
            raise RuntimeError
            yield

    assert entries(model=Dead())[1] == []


# ------------------------------------------------------------------ the photos
def photos(html):
    page, got = entries(html)
    tl.place_photos(got, page)
    return [e.photo.rsplit("/", 1)[-1] for e in got]


def test_the_photo_in_its_row():
    wrong = {4: '<img src="/p/4.jpg" alt="Velora V1">'}  # 27 December: Netflix has the FX3's picture under another camera's name
    assert photos(table(photo=lambda i: wrong.get(i, f'<img src="/p/{i}.jpg" alt="">'))) == [f"{i}.jpg" for i in range(6)]


def test_the_photo_with_its_name():
    html = FILLER + "".join(f"<div>{n}</div>" for n in NAMES) + "".join(f'<img src="/p/{i}.jpg" alt="Photo of the {n} from the front">' for i, n in reversed(list(enumerate(NAMES))))
    assert photos(html) == [f"{i}.jpg" for i in range(6)]  # "Velora V1" does not take the Mini's


@pytest.mark.parametrize("before", [True, False])
def test_the_photo_beside_its_name(before):
    html = FILLER + "".join(f'<div><img src="/p/{i}.jpg"></div><div>{n}</div>' if before else f'<div>{n}</div><div><img src="/p/{i}.jpg"></div>' for i, n in enumerate(NAMES))
    assert photos(html) == [f"{i}.jpg" for i in range(6)]


def test_one_picture_of_them_all_is_nobodys():
    assert photos(FILLER + '<img src="/p/all.jpg">' + "".join(f"<div>{n}</div>" for n in NAMES)) == [""] * 6


@pytest.mark.parametrize("cover", ["own", "same"])
def test_the_photo_on_a_page_of_its_own(cover):
    page, got = entries(FILLER + "".join(f"<li><a href='/c/{i}'>{n}</a></li>" for i, n in enumerate(NAMES)) + "<a href='https://other.example/'>x</a>")

    async def fetch(url):
        i = int(url.rsplit("/", 1)[1])
        return f'<meta property="og:image" content="/cover/{i if cover == "own" else "site"}.jpg"><img src="/stamp/{i}.jpg" alt="{NAMES[i]} stamp">'.encode(), url

    asyncio.run(tl.photos_of_their_pages(got, page, fetch, lambda: False))
    assert [e.photo for e in got] == [f"https://studio.example/{'cover' if cover == 'own' else 'stamp'}/{i}.jpg" for i in range(6)]


# ------------------------------------------------------------------ which page
LINKS = [Source("News: one more camera", "https://news.example/one"), Source("Approved Cameras", SITE), Source("The full list", "https://blog.example/list")]


@pytest.mark.parametrize(("said", "want"), [
    ("SITE: studio.example\nPAGES: 2, 3, 1", [(1, True), (2, False), (0, False)]), ("SITE: https://www.studio.example/x\nPAGES: 3", [(1, True), (2, False), (0, False)]),
    ("SITE: none\nPAGES: 3, 2", [(2, False), (1, False), (0, False)]), ("SITE: udio.example\nPAGES: 2 official", [(1, False), (0, False), (2, False)]),
    ("", [(0, False), (1, False), (2, False)]), ("PAGES: 9, 44, 2", [(1, False), (0, False), (2, False)]),
])  # fmt: skip
def test_the_order(said, want):
    assert asyncio.run(tl.in_order(Picks(order=said), SUBJECT, LINKS)) == [(LINKS[i], o) for i, o in want]


def looked(monkeypatch, sites, order="SITE: studio.example\nPAGES: 2, 3, 1", links=LINKS, render=None, **ask):
    w = ps.ProductWork(ProductAsk(SUBJECT, **ask), model=Picks(order=order, told={n: f"${i + 1}00" for i, n in enumerate(NAMES)} if ask.get("price") else None), render=render)
    web, told = Web(monkeypatch, sites), []

    async def tell(words):
        told.append(words)

    asyncio.run(ps.look(w, links, lambda: False, tell))
    return w, web, told


def test_the_official_list_ends_the_search(monkeypatch):
    more = table([*NAMES, "Old One 1", "Old One 2"])
    w, web, told = looked(monkeypatch, {SITE: table(), "https://blog.example/list": more})
    assert w.got.url == SITE and len(w.got.products) == 6 and not w.got.note and told == ["Looking through the results", "Reading studio.example"]


def test_else_the_longest_with_a_warning(monkeypatch):
    w, _, _ = looked(monkeypatch, {SITE: 403, "https://blog.example/list": table(NAMES[:5]), "https://news.example/one": table(NAMES[:2])})
    assert w.got.host == "blog.example" and len(w.got.products) == 5 and w.got.note == "I could not read studio.example. This is not the maker's own list, so some may be missing."
    assert w.got.note in ps.as_answer(SUBJECT, w.got)


def test_a_page_that_only_a_browser_fills(monkeypatch):
    ran = []

    async def render(url):
        ran.append(url)
        return table(), url

    shell = "<html><title>Hub</title><div id=root></div></html>"
    w, _, _ = looked(monkeypatch, {SITE: shell}, render=render, photo=True)
    assert ran == [SITE] and len(w.got.products) == 6 and w.got.products[2].photo == "https://studio.example/p/2.jpg"
    assert looked(monkeypatch, {SITE: shell})[0].got is None
    ran.clear()
    looked(monkeypatch, {SITE: 403}, render=render)
    assert not ran  # a site that refuses is left alone


def test_a_page_that_leads_home_is_not_read(monkeypatch):
    async def render(url):
        return table(), "http://192.168.1.1/"

    w, _, _ = looked(monkeypatch, {SITE: "<title>x</title>"}, render=render)
    assert w.got is None or "192.168" not in w.got.url


def test_prices_as_the_page_has_them(monkeypatch):
    html = FILLER + "".join(f"<li>{n}<b>${i + 1}00</b></li>" for i, n in enumerate(NAMES))
    html = re.sub(r"<li>(.*?)<b>", r"<li><p>\1</p><b>", html)
    w, _, _ = looked(monkeypatch, {SITE: html}, price=True, under=350)
    assert [(p.name, p.cost) for p in w.got.products] == [(n, f"${i + 1}00") for i, n in enumerate(NAMES[:3])]


# ------------------------------------------------------------------ what comes of it
def test_the_answer_in_the_bubble(monkeypatch):
    s = Screen([(x.title, x.url) for x in LINKS])
    s.products = ps.ProductWork(ProductAsk(SUBJECT), document=False, model=Picks(order="SITE: studio.example\nPAGES: 2"))
    Web(monkeypatch, {SITE: table()})
    _, shows, last = s.steps()
    assert SITE in shows and last.startswith("answer") and last.endswith('done "answered"')
    assert "6 studio approved cameras, from studio.example:" in last and all(f"- {n}" in last for n in NAMES)


def test_a_very_long_answer():
    got = ps.Listing(SITE, "", "", [ps.Product(f"Camera number {i}", facts={"state": "Maine"}) for i in range(300)])
    said = ps.as_answer("the cameras", got)
    assert len(said) < 3600 and "more. Ask for them in Word" in said and "- Camera number 0: Maine" in said


def test_nothing_found_and_nothing_made_up(monkeypatch):
    s = Screen([(x.title, x.url) for x in LINKS])
    s.products = ps.ProductWork(ProductAsk(SUBJECT), document=False, model=Picks())
    Web(monkeypatch, {})
    assert "I found no list of studio approved cameras" in (last := s.steps()[-1]) and "from memory" in last


def test_a_document_without_photos_is_a_table(monkeypatch, tmp_path):
    import zipfile
    from xml.dom import minidom

    opened(monkeypatch, tmp_path)
    got = ps.Listing(SITE, "", "", [ps.Product(n, facts={"state": "Maine"} if i % 2 else {}) for i, n in enumerate(NAMES)], priced=False, total=6, note="This is not the maker's own list, so some may be missing.")
    said = ps.place("Word", "Cameras & Co", [], got, "today", None, False)
    assert "6 from studio.example, with names and states." in said and "no photo" not in said and said.endswith("some may be missing.")
    [file] = (tmp_path / "Documents").iterdir()
    text = zipfile.ZipFile(file).read("word/document.xml").decode()
    minidom.parseString(text)
    assert text.count("<w:tr>") == 7 and ">Name<" in text and ">State<" in text and "some may be missing" in text and "<w:drawing>" not in text
    assert "I could get no photos." in ps.place("Word", "Cameras 2", [], got, "today")


@pytest.mark.parametrize(("said", "document"), [
    ("Find all Netflix approved cameras.", False), ("Find all iPhones that are currently supported with the new software update.", False),
    ("List all US national parks in a Word document.", True), ("Find all the national parks in the US and put them in Word with a photo and the state of each.", True),
])  # fmt: skip
def test_the_session_takes_them(monkeypatch, said, document):
    from tantis.config import Config
    from tantis.server import session as ses

    async def make(cfg, eyes=None):
        return None

    monkeypatch.setattr(ses.solver, "make", make)
    b = SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False, max_turns=10, max_seconds=120.0), provider=SimpleNamespace(brief=True))
    s = SimpleNamespace(cfg=Config(), target_app=None, paper_model=None, label=None, capabilities=["page.read"], local=False, page_source="reader")
    assert asyncio.run(ses.Session.check_products(s, b, said)) and read_by_a_rule(said) and list_ask(said) is not None
    assert b.products.document is document and b.products.render == "reader" and b.products.model is b.provider  # without gpt-oss, the small one


def test_the_app_reads_a_page(monkeypatch):
    from tantis.server import session as ses

    asked = []

    def session(reply):
        async def request(key, kind, seconds, **data):
            asked.append((kind, data["url"], data["query_id"] == key))
            return reply

        return SimpleNamespace(request=request)

    read = lambda reply: asyncio.run(ses.Session.page_source(session(reply), SITE))  # noqa: E731
    assert read({"html": "<p>x</p>", "url": SITE + "2"}) == ("<p>x</p>", SITE + "2") and asked == [("page.read", SITE, True)]
    assert read(None) is None and read({"error": "status 403"}) is None and read({"html": ""}) is None


def test_small_photos_where_a_server_has_them():
    assert ps._small("https://images.ctfassets.net/a/b.png") == f"https://images.ctfassets.net/a/b.png?w={ps.PHOTO}&fm=jpg&bg=rgb%3Affffff"
    assert ps._small("https://x.example/b.png?v=1") == "https://x.example/b.png?v=1" and httpx.URL(SITE) and png()
