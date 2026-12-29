"""27 December: "Can you write me a summary of the ProMaster series of citizen watches? And I want a photo of each watch along
with its name and price. In Word." made up four watches. The list now comes from the shop's page. All shops here are made up;
no request leaves the Mac, nothing is opened, and the real Documents folder is not touched."""

import asyncio
import json
import re
import subprocess
import zipfile
from datetime import date
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from xml.dom import minidom

import httpx
import pytest
from PIL import Image

from tantis import documents
from tantis.brain import products as ps
from tantis.brain import research_paper as rp
from tantis.brain.loop import Brain, RunResult
from tantis.brain.steps import asks_the_web, starts_with_search
from tantis.product_asks import ProductAsk
from tantis.reword import read_by_a_rule
from tantis.server import session as ses

ASKED = "Can you write me a summary of the ProMaster series of citizen watches? And I want a photo of each watch along with its name and price. In Word. In the Word app."
SUBJECT = "the Tidemark series of Velora watches"
LIST = "https://www.velorawatch.example/collection/tidemark"


def png(color="navy", size=(900, 1200)):
    out = BytesIO()
    Image.new("RGBA", size, color).save(out, "PNG")
    return out.getvalue()


def row(i, **more):
    return {
        "productName": f"Tidemark {('Dive', 'Air', 'Land')[i % 3]}", "productId": f"VT0{i:03}-5L", "price": 400 + 10 * i, "currency": "USD",
        "image": {"link": f"/photo/{i}.png"}, "c_dialColor": "Blue", "c_caseWidth": "41", "c_waterResistance": "WR200", **more,
    }  # fmt: skip


def page(rows, total=0, offset=0, title="Tidemark Watches | VELORA", extra=""):
    data = {"menu": [{"name": "Watches"}, {"name": "Clocks"}], "state": {"search": {"hits": rows, "total": total or len(rows), "offset": offset}}}
    return f'<html><head><title>{title}</title></head><body><p>Tidemark watches are made for work under water and in the air above it.</p>{extra}<script type="application/json" id="data">{json.dumps(data)}</script></body></html>'


class Web:
    """A made-up internet: address -> text, bytes or a status."""

    def __init__(self, monkeypatch, sites):
        self.sites, self.asked = sites, []
        monkeypatch.setattr(ps, "public", lambda url: url.startswith("https://"))
        monkeypatch.setattr(ps, "web_client", self.client)

    def answer(self, request):
        url = str(request.url)
        self.asked.append(url)
        got = self.sites.get(url)
        if callable(got := got if got is not None else self.sites.get(url.split("?")[0])):
            got = got(request)
        if got is None:
            return httpx.Response(200, content=png()) if "/photo/" in url else httpx.Response(404)
        return got if isinstance(got, httpx.Response) else httpx.Response(got) if isinstance(got, int) else httpx.Response(200, content=got)

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.answer))

    def read(self, url=LIST, subject=SUBJECT):
        async def go():
            async with self.client() as c:
                return await ps.read_list(c, url, subject)

        return asyncio.run(go())


def paged(count, at_once=5):
    def give(request):
        start = int(parse_qs(urlsplit(str(request.url)).query).get("offset", ["0"])[0])
        return httpx.Response(200, text=page([row(i) for i in range(start, min(count, start + at_once))], count, start))

    return give


# ------------------------------------------------------------------ the list
def test_the_list_over_all_its_pages(monkeypatch):
    got = Web(monkeypatch, {LIST: paged(12)}).read()
    assert len(got.products) == got.total == 12 and got.host == "velorawatch.example"
    first = got.products[0]
    assert (first.name, first.number, first.price, first.currency) == ("Tidemark Dive", "VT0000-5L", 400.0, "USD")
    assert first.photo == "https://www.velorawatch.example/photo/0.png" and first.details == ["Blue dial", "41 mm", "water resistant to 200 m"]
    assert "under water" in got.about


def test_a_site_that_takes_no_offset_ends(monkeypatch):
    web = Web(monkeypatch, {LIST: lambda r: httpx.Response(200, text=page([row(i) for i in range(5)], 30))})
    got = web.read()
    assert len(got.products) == 5 and got.total == 30 and len(web.asked) == 3  # robots.txt, the page, once more


def test_a_sale(monkeypatch):
    rows = [row(1, productPromotions=[{"promotionalPrice": 328}]), row(2, compareAtPrice="$1,250.00", price="$999.50"), row(3)]
    a, b, c = Web(monkeypatch, {LIST: page(rows)}).read().products
    assert (a.price, a.was) == (328, 410) and (b.price, b.was) == (999.5, 1250) and c.was == 0


@pytest.mark.parametrize(("price", "photo", "want"), [
    (12500, "https://cdn.shopify.com/a.png", 125.0), (12500, "/cdn/shop/a.png", 125.0), ("125.00", "/cdn/shop/a.png", 125.0),
    ({"amount": "125.0", "currencyCode": "GBP"}, "/cdn/shop/a.png", 125.0), (12500, "/img/a.png", 12500.0),
])  # fmt: skip
def test_cents(price, photo, want):
    p = ps.as_product({"title": "Tidemark Dive", "price": price, "image": photo}, LIST)
    assert p.price == want and p.currency == ("GBP" if isinstance(price, dict) else "")


def test_the_money_it_is_in():
    rows = [{"name": f"Lamp {i}", "price": 20 + i, "image": f"/{i}.png"} for i in range(3)]
    assert {p.currency for p in ps.products_in(page(rows, extra='<meta property="og:price:currency" content="EUR">'), LIST)[0]} == {"EUR"}
    unsaid = ps.products_in(page(rows), LIST)[0]
    assert {p.currency for p in unsaid} == {""} and ps.money(unsaid[0].price, "") == "20"  # no "$" that nobody said
    assert [ps.money(*x) for x in ((2795, "USD"), (99.5, "GBP"), (80, "SEK"))] == ["$2,795", "\u00a399.50", "80 SEK"]


def test_schema_org(monkeypatch):
    items = [{"@type": "ListItem", "item": {"@type": "Product", "name": f"Tidemark {i}", "image": [f"/photo/{i}.png"], "sku": f"T-{i}00", "offers": {"price": "450.00", "priceCurrency": "EUR"}}} for i in range(4)]
    text = f'<title>Tidemark</title><script type="application/ld+json">{json.dumps({"@type": "ItemList", "itemListElement": items})}</script>'
    got = Web(monkeypatch, {LIST: text}).read()
    assert [(p.name, p.number, p.price, p.currency) for p in got.products][0] == ("Tidemark 0", "T-000", 450, "EUR") and len(got.products) == 4


def test_only_those_that_are_asked_for(monkeypatch):
    rows = [row(i) if i % 2 else row(i, productName=f"Harbor {i}") for i in range(8)]
    got = Web(monkeypatch, {"https://www.velorawatch.example/all": page(rows, title="All Watches | VELORA")}).read("https://www.velorawatch.example/all")
    assert len(got.products) == got.total == 4 and all(p.name.startswith("Tidemark") for p in got.products)


def test_one_step_to_the_nearer_list(monkeypatch):
    home = '<title>VELORA</title><a href="/about/tidemark-story-and-history">Tidemark</a><a href="/collection/tidemark">Tidemark</a><a href="https://other.example/tidemark">Tidemark</a>'
    got = Web(monkeypatch, {"https://www.velorawatch.example/": home, LIST: paged(4)}).read("https://www.velorawatch.example/")
    assert got.url == LIST and len(got.products) == 4


@pytest.mark.parametrize("sites", [
    {LIST: 403}, {LIST: 404}, {LIST: "<title>Tidemark</title><p>Prices from $360. Buy now.</p>"}, {LIST: page([row(1)])},
    {LIST: paged(4), "https://www.velorawatch.example/robots.txt": "User-agent: *\nDisallow: /collection/"},
    {LIST: lambda r: httpx.Response(302, headers={"location": "http://192.168.1.1/admin"})},
    {LIST: '<title>Tidemark</title><script type="application/json">{"a": [{"name": </script>'},
])  # fmt: skip
def test_no_list(monkeypatch, sites):
    web = Web(monkeypatch, sites)
    assert web.read() is None and len(web.asked) <= 2 and not [u for u in web.asked if "192.168" in u]


@pytest.mark.parametrize("at", ["127.0.0.1", "192.168.1.1", "10.0.0.8", "169.254.169.254", "::1", "fe80::1%en0", "100.64.0.1"])
def test_never_the_network_at_home(monkeypatch, at):
    monkeypatch.setattr(ps.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (at, 443))])
    assert not ps.public("https://shop.example/x")
    monkeypatch.setattr(ps.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("8.8.8.8", 443)), (0, 0, 0, "", (at, 443))])
    assert not ps.public("https://shop.example/x")


def test_which_addresses(monkeypatch):
    monkeypatch.setattr(ps.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("8.8.8.8", 443))])
    assert ps.public("https://shop.example/x")
    assert not any(map(ps.public, ("http://shop.example/", "https://me:pw@example.com/", "https://shop.example:8443/", "file:///etc/passwd", "https://")))


def test_who_asks_says_nothing_of_the_owner():
    client = ps.web_client()
    assert "qwen" not in str(client.headers).lower() and not client.cookies and "@" not in client.headers["user-agent"]


def test_words_and_keys():
    assert ps.keys("the ProMaster series of citizen watches") == ["promaster", "citizen", "watch"]
    assert ps.keys("the ProMaster series of citizen watches", "citizenwatch.com") == ["promaster"]
    assert ps.title_of("the ProMaster series of citizen watches") == "ProMaster Series of Citizen Watches"


def test_top_and_under():
    them = [ps.Product(n, p) for n, p in (("Air", 500), ("Dive", 300), ("Air", 700), ("Land", 900))]
    assert [(p.name, p.price) for p in ps.chosen(ProductAsk("x"), them)] == [("Air", 500), ("Air", 700), ("Dive", 300), ("Land", 900)]
    assert [p.price for p in ps.chosen(ProductAsk("x", under=600), them)] == [500, 300] and len(ps.chosen(ProductAsk("x", most=2), them)) == 2


# ------------------------------------------------------------------ the words
class Writer:
    def __init__(self, said):
        self.said, self.asked = said, []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        self.asked.append(messages[-1].content)
        if self.said is None:
            raise RuntimeError("no model")
        yield self.said


TRUE = (
    "Velora watches of the Tidemark series are made for work under water and in the air above it, and each of them has a blue dial. "
    "The kinds are called Tidemark Dive, Tidemark Air and Tidemark Land, and all of them have a case that is 41 mm wide. "
    "Prices start at $400 for the Tidemark Dive, and every one of them is water resistant to 200 m, so they can be worn for swimming."
)


def summary(monkeypatch, said):
    got = Web(monkeypatch, {LIST: paged(3)}).read()
    return " ".join(asyncio.run(ps.summary_of(Writer(said), SUBJECT, got)))


def test_the_summary_keeps_what_the_list_says(monkeypatch):
    lies = " It won the Quillfeather prize for its design. The X-300 costs $1,200. As an AI, I cannot open Word."
    said = summary(monkeypatch, f"**{TRUE}**{lies}")
    assert said == TRUE


def test_all_of_them_only_when_it_is_all():
    them = [ps.Product(f"Tidemark {n}", 400, facts={"movement": m, "dial": "Blue"}) for n, m in (("Dive", "Eco-Drive"), ("Dive", "Eco-Drive"), ("Air", "Automatic"))]
    got = ps.Listing(LIST, "", "", them)
    for bad in ("All models are powered by Eco-Drive.", "Each watch has an automatic movement.", "Made for land and the air, all are powered by Eco-Drive."):
        assert ps._too_much(bad, got), bad
    for fine in ("Most models are powered by Eco-Drive.", "Each watch has an Eco-Drive or automatic movement.", "All of the Tidemark Dive watches are Eco-Drive.", "Each has a blue dial."):
        assert not ps._too_much(fine, got), fine


def test_its_odd_hyphens(monkeypatch):
    assert "water-resistant to 200 m" in summary(monkeypatch, TRUE + " All are water\u2011resistant to 200\u202fm.")


def test_a_second_try(monkeypatch):
    class Twice(Writer):
        async def stream(self, messages, **_):
            self.asked.append(1)
            yield TRUE + (" The X-300 costs $1,200." if len(self.asked) == 1 else " All of them are Tidemark watches.")

    writer = Twice("")
    got = Web(monkeypatch, {LIST: paged(3)}).read()
    said = asyncio.run(ps.summary_of(writer, SUBJECT, got))
    assert len(writer.asked) == 2 and said[0].endswith("All of them are Tidemark watches.")


@pytest.mark.parametrize("said", [None, "", "The X-300 costs $1,200 and the X-900 costs $2,100. " * 8, "As an AI, I cannot create documents."])
def test_a_summary_without_a_good_model(monkeypatch, said):
    got = summary(monkeypatch, said)
    assert "lists 3 for" in got and "$400 (Tidemark Dive) to $420 (Tidemark Land)" in got and "X-300" not in got and "AI" not in got


# ------------------------------------------------------------------ the document
def listing(monkeypatch, count=4):
    web = Web(monkeypatch, {LIST: paged(count), "https://www.velorawatch.example/photo/2.png": 404})
    got = web.read()

    async def photos():
        async with web.client() as c:
            return await ps.add_photos(c, got.products, lambda: False)

    assert asyncio.run(photos()) == count - 1
    return got


def test_the_document(monkeypatch, tmp_path):
    got = listing(monkeypatch)
    got.products[1].name, got.products[1].was = 'Air <"A&T">', 995
    documents.write(ps.layout("Tidemark & Co", ["First.", "Second."], got, "December 27, 2026"), tmp_path / "a.docx")
    z = zipfile.ZipFile(tmp_path / "a.docx")
    assert z.testzip() is None
    for name in z.namelist():
        if name.endswith((".xml", ".rels")):
            minidom.parseString(z.read(name))
    text, rels = z.read("word/document.xml").decode(), z.read("word/_rels/document.xml.rels").decode()
    assert set(re.findall(r'r:(?:embed|id)="(\w+)"', text)) <= set(re.findall(r'Id="(\w+)"', rels))
    assert len([n for n in z.namelist() if n.startswith("word/media/")]) == text.count("<w:drawing>") == 3 and text.count("No photo") == 1
    assert Image.open(BytesIO(z.read("word/media/photo1.jpg"))).format == "JPEG"
    assert text.count("<w:tr>") == 4 and text.count("<w:tc>") == 12 and "$410" in text and "$995" in text and ">All 4<" in text and LIST in text
    with pytest.raises(FileExistsError):
        documents.write(ps.layout("x", [], got, ""), tmp_path / "a.docx")


def opened(monkeypatch, tmp_path, code=0):
    ran = []
    monkeypatch.setattr(ps, "subprocess", SimpleNamespace(run=lambda args, **_: ran.append(args) or SimpleNamespace(returncode=code), TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr("tantis.brain.destination.installed", lambda: {"microsoft word": "/x", "word": "/x", "notes": "/y"})
    monkeypatch.setattr(rp, "subprocess", ps.subprocess)
    monkeypatch.setattr(ps, "Path", SimpleNamespace(home=lambda: tmp_path))
    (tmp_path / "Documents").mkdir(exist_ok=True)
    return ran


def test_where_it_is_put(monkeypatch, tmp_path):
    ran, got = opened(monkeypatch, tmp_path), listing(monkeypatch)
    said = [ps.place(app, 'Watches: "A/B"', ["x"], got, "today") for app in ("Word", "", "")]
    files = sorted(p.name for p in (tmp_path / "Documents").iterdir())
    assert files == ["Watches A B 2.docx", "Watches A B 3.docx", "Watches A B.docx"]
    assert all(r[:3] == ["/usr/bin/open", "-b", "com.microsoft.Word"] for r in ran)
    assert said[0] == "It is open in Word, and saved in Documents as \u201cWatches A B.docx\u201d: 4 from velorawatch.example, with names, prices and photos. 1 had no photo that I could get."
    got.total = 9
    assert "The page has 9; I could read 4." in ps.place("Word", "Z", [], got, "today")
    opened(monkeypatch, tmp_path, code=1)
    assert ps.place("Word", "Y", [], got, "today").startswith("It is saved in Documents as")


# ------------------------------------------------------------------ the steps
LINKS = [("Velora Tidemark review", "https://blog.example/tidemark"), ("Tidemark Watches | VELORA", LIST), ("Watch shop", "https://shop.example/velora")]


def controls(links):
    return [{"role": "AXLink", "title": t, "url": u, "x": 100, "y": 100 + 90 * i, "w": 300, "h": 20} for i, (t, u) in enumerate(links)]


class Screen(ps.ProductSteps):
    """The brain's side of the step."""
    async def _results_in_front(self, exact=False):
        return True


    def __init__(self, links=LINKS, front="Google Chrome", stop=False):
        self.products = ps.ProductWork(ProductAsk(SUBJECT, "Word", True, photo=True, price=True))
        self.cfg = SimpleNamespace(guide=False, dry_run=False)
        self.ring, self.whole_page, self.links, self.front, self.stop, self.told = SimpleNamespace(newest=lambda: None), None, links, front, stop, []

    def _stopping(self):
        return self.stop

    def _fresh_step(self):
        pass

    def _log(self, *a, **k):
        pass

    def frontmost_app(self):
        return self.front

    async def _does(self, words):
        self.told.append(words)

    async def _controls_now(self, frame):
        return controls(self.links)

    def steps(self):
        async def go():
            out = []
            while line := await self._product_step():
                out.append(line)
            return out

        return asyncio.run(go())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    real = asyncio.sleep
    monkeypatch.setattr(ps.asyncio, "sleep", lambda s: real(0))


def test_the_step_is_part_of_the_brain():
    assert issubclass(Brain, ps.ProductSteps) and Brain.products is None


def test_the_steps(monkeypatch):
    web, s = Web(monkeypatch, {LIST: paged(7)}), Screen()
    search, shows, done = s.steps()
    assert search.startswith("open") and "google." in search and "Tidemark" in search
    assert LIST in shows and shows.startswith("open") and "Read 7 entries on velorawatch.example" in done and done.startswith("done")
    assert len(s.products.got.products) == 7 and not [u for u in web.asked if "blog" in u]  # the maker's own page first
    assert s.told == [f"Searching Google for {SUBJECT}", "Reading velorawatch.example"]


def test_a_shop_that_refuses(monkeypatch):
    s = Screen()
    Web(monkeypatch, {LIST: 403, "https://shop.example/velora": page([row(i, productName=f"Velora Tidemark watch {i}") for i in range(3)], title="Velora watches")})
    assert "Read 3 entries on shop.example" in s.steps()[-1] and s.products.refused[0] == "velorawatch.example"


@pytest.mark.parametrize("links", [LINKS, []])
def test_nothing_is_made_up(monkeypatch, links):
    Web(monkeypatch, {})
    s = Screen(links)
    last = s.steps()[-1]
    assert last.startswith("say") and "I made no document" in last and s.products.got is None and not re.search(r"\$\d", last)


def test_no_browser_and_stopped(monkeypatch):
    web = Web(monkeypatch, {LIST: paged(3)})
    assert "No browser" in Screen(front="Finder").steps()[-1] and Screen(stop=True).steps() == [] and not web.asked


# ------------------------------------------------------------------ the session
def check(monkeypatch, text, model="m", target=None, **cfg):
    async def make(c, eyes=None):
        return model if c.solver == rp.SOLVER and eyes is not None else "wrong"

    monkeypatch.setattr(ses.solver, "make", make)
    from tantis.config import Config

    b = SimpleNamespace(cfg=SimpleNamespace(**{"guide": False, "dry_run": False, "max_turns": 10, "max_seconds": 120.0} | cfg), provider=SimpleNamespace(brief=True))
    s = SimpleNamespace(cfg=Config(), target_app=target, paper_model=None, label=lambda v: None, capabilities=[], local=False)
    return asyncio.run(ses.Session.check_products(s, b, text)), s, b


def test_the_request(monkeypatch):
    got, s, b = check(monkeypatch, ASKED)
    assert got and s.paper_model == "m" and b.products.ask.into == "Word" and "citizen watches" in b.products.ask.subject and b.cfg.max_seconds == ps.PRODUCTS_S
    assert check(monkeypatch, ASKED, model=None)[0]  # the list says enough without it
    assert not check(monkeypatch, "What does the Citizen Promaster cost?")[0] and not check(monkeypatch, ASKED, guide=True)[0] and not check(monkeypatch, ASKED, dry_run=True)[0]
    with pytest.raises(rp.PaperError, match="Private"):
        check(monkeypatch, ASKED, target="Safari")


def test_no_other_rule_takes_it():
    assert read_by_a_rule(ASKED) and not asks_the_web(ASKED) and not starts_with_search(ASKED)
    assert asks_the_web("Look up what the Citizen Promaster costs")


def whole(monkeypatch, tmp_path, said=ASKED, model=None):
    """The owner's words, a scripted session: what was opened, the lines for the Mac, all events, the released models."""
    from brain_host import as_brain_host
    from test_server import ack, client, send

    from tantis.providers.fake import FakeProvider

    as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")  # no real key: a task's start checks that one is set
    planner = FakeProvider(script=['done "The planner had it"'])
    planner.brief = True
    monkeypatch.setattr("tantis.server.session.get_provider", lambda *_: planner)

    async def make(cfg, eyes=None):
        return model

    monkeypatch.setattr("tantis.server.session.solver.make", make)
    ran, web = opened(monkeypatch, tmp_path), Web(monkeypatch, {LIST: paged(12)})
    lines, events, released = [], [], []

    async def look(self, task):  # stands in for the browser
        self.products.got = await asyncio.to_thread(web.read)
        return RunResult("done", summary="Read 12 products")

    monkeypatch.setattr(Brain, "run", look)

    async def talk():
        async with client("drive", platform="macos", drive_consent=True, confirmations=False) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"  # the scripted one may not drive
            s.release_solver = lambda *spec: released.append(spec)
            await send(ws, "input.text.append", text=said)
            async with asyncio.timeout(60):
                while True:
                    event = json.loads(await ws.recv())
                    events.append(event)
                    if event["type"] == "computer.commands":
                        for c in event["data"]["cmds"]:
                            lines.append(c["line"])
                            await ack(ws, c)
                    elif event["type"] == "task.updated" and event["data"].get("state") in ("done", "failed", "stopped", "cancelled", "error"):
                        return

    asyncio.run(talk())
    return ran, lines, events, released


def test_from_the_owners_words_to_the_document(monkeypatch, tmp_path):
    ran, lines, events, released = whole(monkeypatch, tmp_path, model=Writer("Nothing."))
    assert events[-1]["data"]["state"] == "done", events[-1]
    [file] = (tmp_path / "Documents").glob("*.docx")
    assert file.name == "ProMaster Series of Citizen Watches.docx" and ran == [["/usr/bin/open", "-b", "com.microsoft.Word", str(file)]]
    z = zipfile.ZipFile(file)
    assert len([n for n in z.namelist() if "media/" in n]) == 12 and z.read("word/document.xml").decode().count("Tidemark Dive") >= 2
    told = json.dumps(events, ensure_ascii=False)
    assert "It is open in Word" in told and "Getting 12 photos" in told and "Writing the summary" in told and (rp.SOLVER,) in released
    assert not [x for x in lines if x.startswith(("type", "press", "click"))]  # the user can go on working


def test_stopped_before_the_document(monkeypatch, tmp_path):
    ran, got = opened(monkeypatch, tmp_path), listing(monkeypatch)
    work = ps.ProductWork(ProductAsk(SUBJECT, "Word", True), got=got)
    assert asyncio.run(ps.finish(work, Writer(TRUE), date(2026, 12, 27), lambda: True)) == "" and not ran and not list((tmp_path / "Documents").iterdir())
