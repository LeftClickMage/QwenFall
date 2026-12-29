"""28 December, the owner: "Can you open a website with the corvo frame map box you provided?", right after Tantis had named one.

It searched for these very words, "you provided" too, took the links of the page that was in front before for the results,
opened a search engine's start page and said "Opened a page about corvo frame map box you provided". The products and pages here are made up."""

import asyncio
import json
from types import SimpleNamespace

import brain_host
import pytest
from test_a_website_about_dec26 import link, opened
from test_brain import FakeDecider, make

from tantis import said_before
from tantis.about_page import front_page, page_about
from tantis.brain import answers, sources, steps
from tantis.said_before import Meant, Said, Which, heard, resolve
from tantis.websites import of_an_engine

BOX = Said("What is a good small mat box?", "The Corvo Frame! is a good choice for a small matte box that holds two filters.")
FRYER = Said("what is the best air fryer", "The best air fryer is the Halden AirPot 5, which costs about $90.\n- It holds five liters.\n- Other good ones are pricier: Brisa Pro (~$140) and Halden AirPot 9 (~$200).")
PLACES = Said("where can I eat in Harbor Town", "Some good places to eat:\n1. **Blue Fern**: small plates and a garden\n2. **Copper Kettle**: soups, cheap\n3. **Osteria Lume** (Pier Street): fresh pasta")
FILM = Said("what is a good movie about rings", "You could watch The Keeper of the Rings, a long film about a ring.")
WATCHES = Said("What is the best corvo watch?", "The best Corvo watches are the Juvane Automatic KX0151-88B for value and the Seamaro Diver QN0260-54C for every day.")
RAIN = Said("what's the weather", "It is 43 degrees and raining.")
ALL = [FRYER, PLACES, FILM, BOX]

# What is said, and the request as it is read. "=" stands for "open a website about".
MEANT = """
Can you open a website with the corvo frame map box you provided? | Can you open a website with the Corvo Frame matte box?
Can you open a website with the corvo frame mat box you provided? | Can you open a website with the Corvo Frame matte box?
= the corvo frame you provided | = Corvo Frame
= the corvo frame you just told me about | = Corvo Frame
= the corvo frame that you recommended | = Corvo Frame
= the matte box you recommended | = the Corvo Frame matte box
= the map box you recommended | = the Corvo Frame matte box
= that matte box you mentioned earlier | = Corvo Frame matte box
= the box you suggested | = the Corvo Frame box
= the one you recommended | = Corvo Frame
= that one you recommended | = Corvo Frame
= the one that you just mentioned | = Corvo Frame
= the thing you told me about | = Corvo Frame
= what you recommended | = Corvo Frame
= what you just said | = Corvo Frame
= the product you gave me | = Corvo Frame
= the one from your answer | = Corvo Frame
= the one you've recommended | = Corvo Frame
= the one you have mentioned before | = Corvo Frame
= the one you picked | = Corvo Frame
= the one you were talking about | = Corvo Frame
= the option you came up with | = Corvo Frame
= the matte box you gave me a minute ago | = the Corvo Frame matte box
= the matte box you recommended, please | = the Corvo Frame matte box, please
= the matte box you recommended in a new tab | = the Corvo Frame matte box in a new tab
= the air fryer you recommended | = Halden AirPot 5
= the air fryer you told me about earlier | = Halden AirPot 5
= the airpot 9 you mentioned | = Halden AirPot 9
= the air pot 9 you mentioned | = Halden AirPot 9
= the brisa you mentioned | = Brisa Pro
= the breeza pro you mentioned | = Brisa Pro
= the second one you listed | = Copper Kettle
= the second place you listed | = Copper Kettle
= the 3rd place you mentioned | = Osteria Lume
= the first place you gave me | = Blue Fern
= the last place you listed | = Osteria Lume
= the cheap place you mentioned | = the Copper Kettle place
= the copper kettle you mentioned | = Copper Kettle
= the coper kettel you mentioned | = Copper Kettle
= the osteria you told me about | = Osteria Lume
= the movie you suggested | = Keeper of the Rings
= the Keeper of the Rings you suggested | = the Keeper of the Rings
look up the matte box you recommended | look up the Corvo Frame matte box
search for the matte box you mentioned | search for the Corvo Frame matte box
search Google for the one you recommended | search Google for Corvo Frame
find me an article on the air fryer you recommended | find me an article on Halden AirPot 5
show me the air fryer you recommended on Amazon | show me Halden AirPot 5 on Amazon
how much is the air fryer you recommended | how much is Halden AirPot 5
how much does the air fryer you mentioned cost | how much does Halden AirPot 5 cost
is the matte box you recommended any good | is the Corvo Frame matte box any good
where can I buy the matte box you suggested | where can I buy the Corvo Frame matte box
where can I buy that one you just mentioned | where can I buy Corvo Frame
when does the restaurant Copper Kettle you mentioned open | when does the Copper Kettle restaurant open
who made the movie you suggested | who made Keeper of the Rings
use look up to find the price of the matte box you recommended | use look up to find the price of the Corvo Frame matte box
write a report about the air fryer you recommended | write a report about Halden AirPot 5
compare the air fryer you recommended with the Ninja | compare Halden AirPot 5 with the Ninja
""".strip().splitlines()

# No request about something that Tantis named: these stay as they are.
OTHERS = """
open the file you saved
open the file you found
open the folder you made
open the document you wrote
open the tab you opened
click the button you mentioned
open the website you mentioned
go to the page you told me about
summarize the answer you gave me
read the summary you gave me again
put what you said in a new note
save the list you gave me in my notes
= matte boxes
= map boxes
= the corvo frame matte box
= what you can do
= how you were made
= the gifts you gave your mother
= things you told your sister
= what to do when you said something wrong
= your favorite movie
= people you may know
= foods you should eat
look up the things you said by Nora Films
look up what you said lyrics
search for songs you gave up on
search for the file you saved
look up the photo you found
what did you say
you gave me the wrong one
you said the first one is cheap
why did you recommend that
send the matte box you recommended to Nora
tell Nora about the air fryer you recommended
text Sam the place you mentioned
type the one you recommended
write the name you mentioned
email Sam the restaurant you recommended
remind me about the movie you suggested
open the video you found
play the video you mentioned
scroll down
open YouTube
what is the best matte box
""".strip().splitlines()


def full(said):
    return " ".join(said.strip().replace("= ", "open a website about ", 1).split()) if said.strip().startswith("= ") else said.strip()


@pytest.mark.parametrize("row", MEANT)
def test_what_is_pointed_to(row):
    said, want = map(full, row.split("|"))
    got = resolve(said, ALL)
    assert isinstance(got, Meant) and got.text == want, got
    assert "you " not in got.text.replace("Can you ", "")


@pytest.mark.parametrize("said", OTHERS)
def test_what_points_to_nothing_that_was_named(said):
    assert resolve(full(said), ALL) is None


@pytest.mark.parametrize("said", ["search for the file you saved", "look up the photo you found", "open a website about the matte box you recommended"])
def test_no_search_with_the_words_that_point(said):
    assert not steps.starts_with_search(said)
    assert steps.starts_with_search("open a website about matte boxes") and steps.starts_with_search("look up what you should eat")


def test_there_are_enough_of_both():
    assert len(MEANT) + len(OTHERS) >= 90


@pytest.mark.parametrize(
    ("said", "earlier", "names"),
    [
        ("open a website about the matte box you recommended", [], ()),
        ("open a website about the matte box you recommended", [RAIN], ()),
        ("open a website about the camera you recommended", [BOX], ()),  # it spoke of no camera
        ("open a website about the place you listed", [PLACES], ("Blue Fern", "Copper Kettle", "Osteria Lume")),
        ("open a website about the restaurant you listed", [PLACES], ("Blue Fern", "Copper Kettle", "Osteria Lume")),
        ("open a website about the halden you mentioned", [FRYER], ("Halden AirPot 5", "Halden AirPot 9")),
        ("look up the video you mentioned", [], ()),
        ("search for the article you told me about", [RAIN], ()),
        ("open a website about the video you mentioned", [], ()),
        ("search YouTube for the song you recommended", [], ()),
        ("look up the matte box you recommended yesterday evening because I want it", [], ()),
        ("open a website about the fifth place you listed", [PLACES], ("Blue Fern", "Copper Kettle", "Osteria Lume")),
    ],
)
def test_what_cannot_be_told_is_asked(said, earlier, names):
    got = resolve(said, earlier)
    assert isinstance(got, Which) and got.names == names and got.says.endswith("?")
    assert page_about(said) is None and not steps.starts_with_search(said)  # and nothing searches for "you recommended"


@pytest.mark.parametrize(("said", "name"), [("the second one", "Copper Kettle"), ("Copper Kettle", "Copper Kettle"), ("osteria", "Osteria Lume"), ("the first one please", "Blue Fern"),
                                            ("I mean the blue fern", "Blue Fern"), ("open YouTube", ""), ("never mind", ""), ("what time is it", ""), ("the fifth one", "")])  # fmt: skip
def test_the_answer_to_which_one(said, name):
    got = said_before.chosen(resolve("open a website about the restaurant you listed", [PLACES]), said)
    assert (got.text if got else "") == (f"open a website about {name}" if name else "")


@pytest.mark.parametrize(
    ("said", "last", "want"),
    [
        ("open a website about mat boxes", BOX, "open a website about matte boxes"),
        ("what is the best mat box", BOX, "what is the best matte box"),
        ("is a cannon camera any good", Said("which camera", "A Canon camera is a safe choice."), "is a Canon camera any good"),
        # nothing close, another neighbour, or a word that is right:
        ("open a website about map boxes", BOX, None),
        ("where can I buy a yoga mat", BOX, None),
        ("what is a mat finish", BOX, None),
        ("how do I bake dog bread", Said("which dog", "A small dog breed is the pug."), None),
        ("where can I buy tin foil", Said("what foil", "Take thin foil."), None),
        ("what does a young man wear", Said("what do they wear", "Many young men wear suits."), None),
        ("how tall is model 3", Said("which", "Take model 5."), None),
        ('type "mat box"', BOX, None),
        ("open a website about mat boxes", RAIN, None),
        ("open a website about mat boxes", None, None),
        # A name only has to sound close, beside the same other word:
        ("Open up a website with the Corvo Uvane Automatic Watch.", WATCHES, "Open up a website with the Corvo Juvane Automatic Watch."),
        ("open a website about the Juvane Automatic", WATCHES, None),
        ("open a website about the Uvane Bracelet", WATCHES, None),  # nothing there has that neighbour
        ("open a website about the uvane automatic", WATCHES, None),  # not written as a name
        ("open a website about the Melvin Automatic", WATCHES, None),
        ("open a website about the Gold Automatic", Said("which watch", "The Cold Automatic is a good one."), None),  # words of English, both of them
        ("open a website about Jon Tarrow", Said("who", "Joan Tarrow wrote it."), None),
    ],
)
def test_a_word_heard_wrong(said, last, want):
    assert heard(said, last) == (want or said)


def test_from_an_answer_before_the_last_one_only_a_name_is_put_right():
    assert heard("open a website about the Uvane Automatic", WATCHES, names=True) == "open a website about the Juvane Automatic"
    assert heard("open a website about mat boxes", BOX, names=True) == "open a website about mat boxes"


# ------------------------------------------------------------------ the page that opens
@pytest.mark.parametrize(
    ("url", "engine"),
    [
        ("https://duckduckgo.com/?t=ffab", True), ("https://duckduckgo.com/", True), ("https://duckduckgo.com/?q=a+box&t=ffab", True), ("https://duckduckgo.com/y.js?ad_domain=x.example", True),
        ("https://www.google.com/", True), ("https://www.google.com/search?q=box", True), ("https://www.google.co.uk/aclk?sa=l", True), ("https://www.bing.com/search?q=box", True), ("https://search.brave.com/search?q=box", True),
        ("https://www.googleadservices.com/pagead/aclk?x=1", True), ("https://duckduckgo.com/about", False), ("https://boxes.example/?q=box", False), ("https://en.wikipedia.org/wiki/DuckDuckGo", False),
        ("https://ask.example/a", False), ("https://corvoframe.example/", False),
    ],
)  # fmt: skip
def test_a_search_engine_is_no_page_about_something(url, engine):
    assert of_an_engine(url) is engine


def test_front_pages_with_a_mark_of_where_one_comes_from():
    assert front_page("https://duckduckgo.com/?t=ffab") and front_page("https://sony.example/?utm_source=x&ref=y") and not front_page("https://a.example/?p=12")
    assert front_page("https://a.example/en/us/") and not front_page("https://a.example/best")


@pytest.mark.parametrize(
    ("words", "said", "fits"),
    [
        ("the Corvo Frame matte box", ("Corvo Frame review", "https://notes.example/a"), True), ("the Corvo Frame matte box", ("Shop", "https://corvoframe.example/shop/1"), True),
        ("the Corvo Frame matte box", ("Matte boxes for every rig", "https://rigs.example/matte-boxes"), False), ("Halden AirPot 9", ("Halden AirPot 5 review", "https://a.example/halden-airpot-5"), False),
        ("Corvo Juvane Automatic Watch", ("Corvo automatic watches", "https://a.example/corvo-automatic-watch"), False), ("Corvo Juvane Automatic Watch", ("Juvane review", "https://a.example/corvo-juvane"), True),
        ("Juvane Automatic KX0151-88B", ("Corvo Juvane Automatic review", "https://a.example/b"), True), ("Juvane Automatic KX0151-88B", ("Corvo Juvane Automatic KX0150-81L", "https://a.example/b"), False),
        ("Halden AirPot 9", ("AirPot 9 tested", "https://a.example/b"), True), ("coral reefs", ("Coral reef - Wikipedia", "https://en.wikipedia.org/wiki/Coral_reef"), True), ("coral reefs", ("Learn about the engine", "https://e.example/x"), False),
    ],
)  # fmt: skip
def test_whether_a_page_is_about_it(words, said, fits):
    assert sources.bears_out(words, *said) is fits


LOGO = link("Learn about DuckDuckGo", "https://duckduckgo.com/?t=ffab", 40)
OLD = [LOGO, link("Lens rental in Harbor Town", "https://lenses.example/rental/harbor", 200), link("Best tripods of the year", "https://tripods.example/best/list", 300)]
GOOGLE = "https://www.google.com/search?q=Corvo+Frame+matte+box"
GOOD = link("Corvo Frame matte box: a first look | Rig Notes", "https://rignotes.example/corvo-frame-first-look", 200)
SHOP = link("Matte boxes for every rig", "https://rigs.example/matte-boxes/all", 100)


class Browser:
    """What is in front: the page of before for `late` more looks, then what was opened last. `goes`: where an address leads."""

    def __init__(self, results, late=0, before="https://duckduckgo.com/?q=lens+rental&t=ffab", goes=None, texts=(), known=True, behind=0, blank=lambda _pages: False):
        self.results, self.late, self.before, self.goes, self.texts, self.known, self.ran = results, late, before, goes or {}, texts, known, []
        self.behind, self.blank = behind, blank  # so many looks another app is in front once the search is open; is the page undrawn?

    def app(self):
        if opened([str(r) for r in self.ran]) and self.behind > 0:
            self.behind -= 1
            return "Notes"
        return "Zen"

    def at(self):
        pages = opened([str(r) for r in self.ran])
        if not pages:
            return self.before
        if len(pages) == 1 and self.late > 0:
            self.late -= 1
            return self.before
        return self.goes.get(pages[-1], pages[-1])

    async def page_address(self):
        return self.at() if self.known else None

    async def whole_page(self, _frame):
        return self.results if not self.known or "google" in self.at() else OLD

    async def page_text(self):
        return list(self.texts), []


def run(monkeypatch, browser, said="open a website about the Corvo Frame matte box", pages=(), script=(), brief=True, names=()):
    brain_host.as_brain_host(monkeypatch, "macos")
    from tantis.brain import loop

    for module in (steps, loop):
        monkeypatch.setattr(module, "blank_page", lambda *_: browser.blank(opened([str(r) for r in browser.ran])))
    monkeypatch.setattr(loop, "LOAD_WAIT_S", 0.1)
    monkeypatch.setattr(steps, "RESULTS_WAIT", 1)
    monkeypatch.setattr(sources, "LOAD_S", 0.6)

    async def first(_provider, prompt, *_a, **_k):
        return "1, 2, 3" if "Reply with only their numbers" in prompt else ""

    monkeypatch.setattr(sources, "_ask", first)
    brain, provider, _, _ = make([*script] or ['note "It has been done."\n', 'done "Done"\n'], FakeDecider({"risk": 0, "step_done": 0.9}), max_turns=8, platform="macos", verify_done=False, dry_run=False)
    provider.brief = brief
    brain.eyes, brain.table, brain.space, brain.about_pages = provider, None, "norm1000", pages
    brain.about_names = names
    brain.frontmost_app = browser.app
    brain.whole_page, brain.page_address, brain.page_text, brain.print = browser.whole_page, browser.page_address, browser.page_text, browser.ran.append
    result = asyncio.run(brain.run(said))
    return opened([str(r) for r in browser.ran]), result.summary


@pytest.mark.parametrize("late", [0, 2])
def test_the_links_of_the_page_before_are_not_the_results(monkeypatch, late):
    pages, said = run(monkeypatch, Browser([LOGO, SHOP, GOOD], late))
    assert pages == [GOOGLE, GOOD["url"]] and said == "Opened a page about the Corvo Frame matte box"


def test_when_the_search_never_comes_up_nothing_is_opened(monkeypatch):
    pages, said = run(monkeypatch, Browser([GOOD], late=1000))
    assert pages == [GOOGLE] and "did not come up" in said and "Opened a page" not in said


def test_an_address_that_nobody_knows_stops_nothing(monkeypatch):
    pages, said = run(monkeypatch, Browser([LOGO, GOOD], known=False))
    assert pages == [GOOGLE, GOOD["url"]] and said.startswith("Opened a page about")


def test_only_pages_about_something_else(monkeypatch):
    pages, said = run(monkeypatch, Browser(OLD))
    assert pages == [GOOGLE] and "I found no page" in said


def test_the_next_one_when_a_page_leads_somewhere_else(monkeypatch):
    more = link("Corvo Frame on test", "https://second.example/corvo-frame", 400)
    pages, said = run(monkeypatch, Browser([GOOD, more], goes={GOOD["url"]: "https://rignotes.example/"}))
    assert pages == [GOOGLE, GOOD["url"], more["url"]] and said.startswith("Opened a page about")


def test_a_page_that_is_about_something_else_is_not_said_to_be_it(monkeypatch):
    pages, said = run(monkeypatch, Browser([SHOP]))
    assert pages == [GOOGLE, SHOP["url"]] and said.startswith("I found no page that is clearly about") and "rigs.example" in said
    pages, said = run(monkeypatch, Browser([SHOP], texts=["Home", "The Corvo Frame is the smallest matte box we sell."]))
    assert said.startswith("Opened a page about")  # its text has it


@pytest.mark.parametrize("behind", [1, 2, 4])
def test_the_browser_comes_to_the_front_late(monkeypatch, behind):
    pages, said = run(monkeypatch, Browser([GOOD], behind=behind))
    assert pages == [GOOGLE, GOOD["url"]] and said == "Opened a page about the Corvo Frame matte box"


def test_the_browser_stays_behind(monkeypatch):
    pages, said = run(monkeypatch, Browser([GOOD], behind=10_000))
    assert pages == [GOOGLE] and "the browser did not come to the front" in said and "I opened no page" in said


def test_the_results_are_drawn_late(monkeypatch):
    looks = iter([True] * 6)
    pages, said = run(monkeypatch, Browser([GOOD], blank=lambda pages: bool(pages) and next(looks, False)))
    assert pages == [GOOGLE, GOOD["url"]] and said.startswith("Opened a page about")


def test_a_page_that_stays_blank(monkeypatch):
    pages, said = run(monkeypatch, Browser([GOOD], blank=bool))
    assert pages == [GOOGLE] and "the page stays blank" in said and "I opened no page" in said
    more = link("Corvo Frame on test", "https://second.example/corvo-frame", 400)
    pages, said = run(monkeypatch, Browser([GOOD, more], blank=lambda pages: pages[-1:] == [GOOD["url"]]))
    assert pages == [GOOGLE, GOOD["url"], more["url"]] and said.startswith("Opened a page about")  # the next one
    pages, said = run(monkeypatch, Browser([GOOD], blank=lambda pages: len(pages) == 2))
    assert said.startswith("The page that I opened for the Corvo Frame matte box stays blank") and "rignotes.example" in said


def test_a_model_that_says_done_on_the_page_of_results(monkeypatch):
    """Another planner, for which code does not lead."""
    search, page = f'open "{GOOGLE}"\n', f'open "{GOOD["url"]}"\n'
    pages, said = run(monkeypatch, Browser([GOOD]), script=[search, 'done "Done"\n', page, 'done "The page is open"\n'], brief=False)
    assert pages == [GOOGLE, GOOD["url"]] and said == "The page is open"
    pages, said = run(monkeypatch, Browser([GOOD]), script=[search, *['done "Done"\n'] * 12], brief=False)
    assert pages == [GOOGLE] and said == "Only the search for the Corvo Frame matte box is open, no page about it"
    pages, said = run(monkeypatch, Browser([GOOD]), "open Google and search for matte boxes", script=[search, 'done "It is open"\n'], brief=False)
    assert "about" not in said  # the results were all that was wanted


def test_the_page_that_the_answer_was_read_from(monkeypatch):
    known = (("Google", "https://www.google.com/search?q=mat+box"), ("Ten boxes", "https://ten.example/list"), ("Corvo Frame tested", "https://tests.example/corvo-frame"))
    pages, said = run(monkeypatch, Browser([GOOD]), pages=known)
    assert pages == ["https://tests.example/corvo-frame"] and said.startswith("Opened a page about")
    pages, said = run(monkeypatch, Browser([GOOD], goes={"https://tests.example/corvo-frame": "https://tests.example/"}), pages=known)
    assert pages == ["https://tests.example/corvo-frame", GOOGLE, GOOD["url"]]


# ------------------------------------------------------------------ one request after the other
async def settled(s):
    while s.job is not None and not s.job.done():
        await asyncio.sleep(0.01)


async def _task(ws, s, text):
    """Sends it, and gives what was said and how the task ended."""
    from test_server import send

    await send(ws, "input.text.append", text=text)
    said, ended = [], None
    async with asyncio.timeout(10):
        while True:
            e = json.loads(await ws.recv())
            if e["type"] == "say":
                said.append(e["data"]["text"])
            if e["type"] == "task.updated" and e["data"]["state"] == "done":
                ended = e["data"]
                await settled(s)
                return said, ended


def session(monkeypatch, *found):
    """A session whose lookups find `found`, one after the other, and the tasks that reach the steps."""
    from tantis.brain import lookup
    from tantis.brain.loop import Brain, RunResult
    from tantis.providers.fake import FakeProvider
    from tantis.server.session import Session

    ran, found = [], list(found)

    async def look_up(question, *_a, **_k):
        return found.pop(0)

    async def steps_of(self, task):
        ran.append((task, self.about_pages))
        return RunResult("done", "Opened a page about it")

    async def online(*_a):
        return False

    monkeypatch.setattr(lookup, "look_up", look_up)
    monkeypatch.setattr("tantis.online.offline", online)
    monkeypatch.setattr(Brain, "run", steps_of)
    monkeypatch.setattr(FakeProvider, "brief", True, raising=False)
    monkeypatch.setattr(Session, "scripted_ok", lambda self, mode: True)
    return ran


def test_the_two_requests_one_after_the_other(monkeypatch):
    from tantis.brain import lookup
    from test_server import client

    page = ("Corvo Frame tested", "https://tests.example/corvo-frame")
    ran = session(monkeypatch, lookup.Looked(answer=BOX.answer, sources=[page]))

    async def go():
        async with client("background", capabilities=["page.read"]) as (ws, s):
            s.memory = "likes tea"  # without Memory nothing is kept
            said, _ = await _task(ws, s, "use look up to find a good small mat box")
            assert said == [BOX.answer]
            _, ended = await _task(ws, s, "Can you open a website with the corvo frame map box you provided?")
            assert ended["title"] == "Can you open a website with the Corvo Frame matte box?"

    asyncio.run(go())
    assert ran == [("Can you open a website with the Corvo Frame matte box?", (page,))]


def test_which_one_is_asked_and_the_answer_goes_on(monkeypatch):
    from tantis.brain import lookup
    from test_server import client

    ran = session(monkeypatch, lookup.Looked(answer=PLACES.answer))

    async def go():
        async with client("background", capabilities=["page.read"]) as (ws, s):
            s.memory = "likes tea"
            await _task(ws, s, "use look up to find where to eat in Harbor Town")
            said, ended = await _task(ws, s, "open a website about the restaurant you listed")
            assert said == ["Which restaurant do you mean: Blue Fern, Copper Kettle or Osteria Lume?"] and ended["waits"] and not ran
            await _task(ws, s, "the second one")

    asyncio.run(go())
    assert [task for task, _ in ran] == ["open a website about Copper Kettle"]


def test_without_an_answer_before_it_nothing_is_searched_for(monkeypatch):
    from test_server import client

    ran = session(monkeypatch)

    async def go():
        async with client("background", capabilities=["page.read"]) as (ws, s):
            said, ended = await _task(ws, s, "open a website about the matte box you recommended")
            assert said == ["I cannot tell which matte box you mean. What is it called?"] and ended["waits"]

    asyncio.run(go())
    assert not ran


def test_what_is_kept_of_the_answers(monkeypatch):
    from test_hidden_lookup_dec28 import session as plain

    s = plain(set(), [])
    s.memory, now = "likes tea", s.clock.now()
    s.user_tasks |= {1, 2, 3}
    s.remember(SimpleNamespace(title=BOX.question, id=1), "answered", BOX.answer)
    s.remember(SimpleNamespace(title="read me the message from Sam", id=2), "answered", "Sam says that the Halden AirPot 5 is great.")
    s.remember(SimpleNamespace(title="what is a good air fryer", id=9), "answered", "The Brisa Pro.")  # no task of the user's
    assert [said.answer for _, _, said in s.answers] == [BOX.answer]
    said = "open a website about the one you recommended"
    assert s.as_meant(said, s.mode) == ("open a website about Corvo Frame", None)
    assert s.as_meant("open a website about mat boxes", s.mode)[0] == "open a website about matte boxes"
    assert s.as_meant(said, "another mode")[1] is not None
    monkeypatch.setattr(s.clock, "now", lambda: now + said_before.HEARD_S + 60)
    assert s.as_meant("open a website about mat boxes", s.mode)[0] == "open a website about mat boxes"
    assert s.as_meant(said, s.mode)[0] == "open a website about Corvo Frame"
    monkeypatch.setattr(s.clock, "now", lambda: now + said_before.POINTS_S + 60)
    assert s.as_meant(said, s.mode)[1] is not None
    monkeypatch.setattr(s.clock, "now", lambda: now)
    s.remember(SimpleNamespace(title=WATCHES.question, id=1), "answered", WATCHES.answer)
    s.remember(SimpleNamespace(title="open a website about it", id=2), "Done")  # a task that failed, in between
    s.remember(SimpleNamespace(title=RAIN.question, id=3), "answered", RAIN.answer)  # and an answer on something else
    assert s.as_meant("Open up a website with the Corvo Uvane Automatic Watch.", s.mode)[0] == "Open up a website with the Corvo Juvane Automatic Watch."
    s.memory = ""
    assert s.as_meant(said, s.mode)[1].names == () and not s.answers


def test_the_model_keeps_the_earlier_tasks_for_what_is_left_to_it():
    assert answers.may_follow_up("please click on the big blue button you mentioned")
    assert answers.may_follow_up("open the website that you just recommended")


# ------------------------------------------------------------------ "those two watches", without "you said"
A, B = "Juvane Automatic KX0151-88B", "Seamaro Diver QN0260-54C"
THREE = Said("which small cameras are good", "Good small cameras:\n1. Orvo K5: light\n2. Halden Mini: cheap\n3. Tarrow X2: sharp")
SEVERAL = {
    "Open up a website with those two watches.": (A, B), "open a website with both of them": (A, B), "open a page for each of those watches": (A, B), "show me those two on a website": (A, B),
    "open up a website with these watches": (A, B), "open a website about both watches": (A, B), "open a website about the two watches": (A, B), "open a website about them": (A, B), "find me an article about those": (A, B),
    "open a website about the watches you recommended": (A, B), "open a website about both watches you mentioned": (A, B), "open a website about the two watches you gave me": (A, B),
    "open a website with the second one": (B,), "open a website about the first watch": (A,), "open a website about the last one please": (B,),
}  # fmt: skip


@pytest.mark.parametrize("said", SEVERAL)
def test_those_two(said):
    got = resolve(said, [BOX, WATCHES])
    assert isinstance(got, Meant) and all(n in got.text for n in SEVERAL[said]) and not said_before.points_here(got.text)
    assert got.names == SEVERAL[said] or len(SEVERAL[said]) == 1 and got.name == SEVERAL[said][0]
    if any(w in said for w in ("those", "these", "them", "you ", " one")):  # "both watches" is a topic, too, when nothing was named before
        assert page_about(said) is None and not steps.starts_with_search(said)


def test_those_two_in_a_search_and_after_something_else():
    assert resolve("look up those two watches", [WATCHES]).text == f"look up {A} and {B}" and resolve("look up those two watches", [WATCHES]).names == ()
    assert resolve("open a website about those two watches", [WATCHES, THREE]).names == (A, B)  # the noun says which answer
    assert resolve("open a website about it", [BOX]).name == "Corvo Frame" and resolve("open a website about that one", [WATCHES]).names == (A, B)


@pytest.mark.parametrize(("said", "reply", "names"), [("open a website with those two cameras", "the first two", ("Orvo K5", "Halden Mini")), ("open a website with those two", "the Orvo and the Tarrow", ("Orvo K5", "Tarrow X2")),
                                                      ("open a website with both cameras", "all of them", ("Orvo K5", "Halden Mini", "Tarrow X2")), ("open a website with those two cameras", "never mind", None)])  # fmt: skip
def test_two_of_three_are_asked_about(said, reply, names):
    got = resolve(said, [THREE])
    assert isinstance(got, Which) and "two" in got.says and got.says.endswith("Orvo K5, Halden Mini or Tarrow X2?")
    after = said_before.chosen(got, reply)
    assert (after.names if after else None) == names


@pytest.mark.parametrize("said", ["open a website with those two watches", "open a website about both of them", "look up those two", "open a website about that watch"])
def test_nothing_that_fits_is_asked_about(said):
    for earlier in ([], [RAIN]) if "watch" in said else ([],):
        got = resolve(said, earlier)
        assert isinstance(got, Which) and not got.names and got.says.startswith("I cannot tell which")


@pytest.mark.parametrize("said", ["open a website about wearing two watches", "find a website that compares two watches", "open a site with these ingredients: flour, eggs", "open a website about both world wars", "open a website about the first world war",
                                  "open a website about the two hemispheres", "open a website about these days", "open a website about those who served", "close those two tabs", "open those files", "move both windows", "send these photos",
                                  "look up those two tabs", "open both windows", "open a website about this song", "open those two", "click the second one", "open a website about watches", "open a site about that new pocket camera"])  # fmt: skip
def test_what_stays_as_it_was(said):
    assert resolve(said, [BOX, WATCHES]) is None


BOTH = link("Juvane Automatic or Seamaro Diver? Two Corvo watches", "https://both.example/juvane-seamaro", 200)
ONE, TWO = link("Corvo Juvane Automatic review", "https://one.example/juvane", 200), link("Corvo Seamaro Diver QN0260-54C", "https://two.example/seamaro", 300)
BLOG = link("Wearing those two watches at once", "https://blog.example/two-watches", 100)
THOSE = f"open a website with {A} and {B}"


def test_one_page_that_has_both(monkeypatch):
    pages, said = run(monkeypatch, Browser([BLOG, ONE, BOTH]), THOSE, names=(A, B))
    assert len(pages) == 2 and "google" in pages[0] and pages[1] == BOTH["url"] and said == "Opened a page about the Juvane Automatic and the Seamaro Diver"
    known = (("The best Corvo watches", "https://list.example/best"),)  # what the answer was read from, by its text
    pages, said = run(monkeypatch, Browser([BLOG], texts=["The Juvane Automatic is good value", "The Seamaro Diver for every day"]), THOSE, known, names=(A, B))
    assert pages == ["https://list.example/best"] and said.startswith("Opened a page about the Juvane Automatic and")


def test_a_page_for_each(monkeypatch):
    pages, said = run(monkeypatch, Browser([BLOG, TWO, ONE]), THOSE, names=(A, B))
    assert pages[1:] == [ONE["url"], TWO["url"]] and said == "Opened a page for the Juvane Automatic and one for the Seamaro Diver"


def test_one_is_missing(monkeypatch):
    pages, said = run(monkeypatch, Browser([BLOG, ONE]), THOSE, names=(A, B))
    assert ONE["url"] in pages and BLOG["url"] not in pages and said == "Opened a page for the Juvane Automatic. I found none that is clearly about the Seamaro Diver"
    pages, said = run(monkeypatch, Browser([BLOG]), THOSE, names=(A, B))
    assert all("google" in p for p in pages) and said.startswith("I found no page that is clearly about the Juvane Automatic or the Seamaro Diver")
    pages, said = run(monkeypatch, Browser([ONE], behind=10_000), THOSE, names=(A, B))
    assert len(pages) == 1 and "did not come to the front" in said


def test_those_two_watches_right_after_the_answer(monkeypatch):
    from tantis.brain import lookup
    from tantis.brain.loop import Brain
    from test_server import client

    ran = session(monkeypatch, lookup.Looked(answer=WATCHES.answer))
    names, first = [], Brain.run

    async def noted(self, task):
        names.append(self.about_names)
        return await first(self, task)

    monkeypatch.setattr(Brain, "run", noted)

    async def go():
        async with client("background", capabilities=["page.read"]) as (ws, s):
            s.memory = "likes tea"
            await _task(ws, s, "use look up to find the best corvo watch")
            await _task(ws, s, "Open up a website with those two watches.")

    asyncio.run(go())
    assert [task for task, _ in ran] == [f"Open up a website with {A} and {B}."] and names == [(A, B)]
