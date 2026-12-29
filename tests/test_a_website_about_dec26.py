"""26 December: "Can you open up a website about the new Sony camera?" opened sony.com, the brand's front page, which the
small model wrote as the address. The words decide it now: a search, and one of its pages that is about that."""

import asyncio

import brain_host
import pytest
from test_brain import FakeDecider, make

from tantis import files, instant, leading, reword
from tantis.about_page import PageAbout, front_page, page_about
from tantis.brain import sources, steps
from tantis.commands import parse_line
from tantis.websites import site_search

SAID = "Can you open up a website about the new Sony camera?"


def link(title, url, y):
    return dict(role="AXLink", title=title, url=url, x=200, y=y, w=500, h=30, enabled=True)


RESULTS = [
    link("Sponsored Buy the new Sony camera", "https://deals.example.com/aclk?x=1", 100),
    link("Sony camera deals this week", "https://www.example.com/aclk?sa=l", 130),
    link("Images", "https://www.google.com/search?tbm=isch", 160),
    link("Sony | Official Website https://www.sony.com", "https://www.sony.com/", 220),
    link("Sony Electronics United States", "https://electronics.sony.com/en-us/", 260),
    link("Sony camera launch - YouTube", "https://www.youtube.com/watch?v=abc", 300),
    link("Sony's new camera: our first look | Camera Notes", "https://cameranotes.example/sony-new-camera-first-look", 400),
    link("Sony camera review | Fotoschool", "https://fotoschool.example/reviews/sony-camera", 500),
]


def run(monkeypatch, said, results=RESULTS, step_done=0.9):
    """The whole task, with a model that would write what it wrote on the day."""
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(steps, "RESULTS_WAIT", 1)
    monkeypatch.setattr(sources, "LOAD_S", 0.1)

    async def first(_provider, prompt, *_a, **_k):
        return "1, 2, 3" if "Reply with only their numbers" in prompt else ""

    monkeypatch.setattr(sources, "_ask", first)
    brain, provider, _, _ = make(['open "https://sony.com"\n', 'done "Sony\'s website is open"\n'], FakeDecider({"risk": 0, "step_done": step_done}), max_turns=6, platform="macos", verify_done=False, dry_run=False)
    provider.brief = True
    brain.eyes, brain.table, brain.space = provider, None, "norm1000"
    brain.frontmost_app = lambda: "Zen"

    async def whole_page(_frame):
        return results

    brain.whole_page = whole_page
    ran = []
    brain.print = ran.append
    asyncio.run(brain.run(said))
    return [str(r) for r in ran]


def opened(ran):
    return [parse_line(line[line.index('open "') :]).args["text"] for line in ran if 'open "http' in line]


def test_the_request_ends_on_a_page_about_the_camera(monkeypatch):
    ran = run(monkeypatch, SAID)
    pages = opened(ran)
    assert len(pages) == 2, ran
    assert pages[0].startswith("https://www.google.com/search?q=new+Sony+camera")
    assert pages[1] == "https://cameranotes.example/sony-new-camera-first-look"
    assert any("Opened a page about the new Sony camera" in line for line in ran), ran


def test_a_doubting_verifier_does_not_send_the_model_on(monkeypatch):
    ran = run(monkeypatch, SAID, step_done=0.1)
    assert len(opened(ran)) == 2 and not any("sony.com" in line for line in ran), ran


def test_only_front_pages_and_ads_leave_the_results_open(monkeypatch):
    ran = run(monkeypatch, SAID, RESULTS[:5])
    assert len(opened(ran)) == 1 and any("found no page" in line for line in ran), ran


def test_the_named_site_is_the_one(monkeypatch):
    results = [*RESULTS, link("Sony camera - Wikipedia", "https://en.wikipedia.org/wiki/Sony_camera", 900)]
    ran = run(monkeypatch, "Open the Wikipedia page about Sony cameras", results)
    assert opened(ran)[-1] == "https://en.wikipedia.org/wiki/Sony_camera", ran


@pytest.mark.parametrize(
    ("said", "words", "site"),
    [
        (SAID, "the new Sony camera", ""),
        ("Open a website about the new Sony camera", "the new Sony camera", ""),
        ("open up a page about the latest iPhone", "the latest iPhone", ""),
        ("Pull up an article about the James Webb telescope, please.", "the James Webb telescope", ""),
        ("Can you bring up a site about sourdough bread for me?", "sourdough bread", ""),
        ("open a web page on the French Revolution", "the French Revolution", ""),
        ("Find me an article about coral reefs", "coral reefs", ""),
        ("show me a website about learning piano", "learning piano", ""),
        ("I want a website about mechanical keyboards", "mechanical keyboards", ""),
        ("open a news article about the Mars mission", "the Mars mission", ""),
        ("Open a good website about rock and roll", "rock and roll", ""),
        ("Open a website about Mr. Rogers", "Mr. Rogers", ""),
        ("Hey, can you please open a website about life on Mars", "life on Mars", ""),
        ("In Safari, open a website about the new Sony camera", "the new Sony camera", ""),
        ("open Zen and open a website about the new Sony camera", "the new Sony camera", ""),
        ("open a website about the new Sony camera in a new tab", "the new Sony camera", ""),
        ("open a website about the new Sony camera on Google", "the new Sony camera", ""),
        ("open a website about frogs so I can read it", "frogs", ""),
        ("open a website about the new camera from Sony", "the new camera from Sony", ""),
        ("open a website about YouTube's history", "YouTube's history", ""),
        ("open a website about sony.com's outage", "sony.com's outage", ""),
        ("open the Wikipedia page about the Eiffel Tower", "the Eiffel Tower", "Wikipedia"),
        ("open a Wikipedia article about black holes", "black holes", "Wikipedia"),
        ("find an article about the new Sony camera on The Verge", "the new Sony camera", "The Verge"),
        ("find me a page about mechanical keyboards on Reddit", "mechanical keyboards", "Reddit"),
        ("open an article on The Verge about foldable phones", "foldable phones", "The Verge"),
        ("open a page about the new camera on Sony's website", "the new camera", "Sony"),
    ],
)
def test_wordings(said, words, site):
    assert page_about(said) == PageAbout(words, site), said
    assert steps.starts_with_search(said) and steps.asks_the_web(said)
    assert instant.match(said, app="Zen", platform="macos") is None
    assert leading.first_step(said + ". Then close it", "Zen") is None or "open Zen" in said
    assert not reword.may_reword(said) or reword.read_by_a_rule(said)


@pytest.mark.parametrize(
    "said",
    [
        # the site itself
        "open Sony's website", "go to sony.com", "open the Sony website", "open the website of Sony", "Open Wikipedia", "take me to the Apple website",
        # several: sources.py
        "open several websites about the new Sony camera", "open a few websites about coral reefs", "open websites about frogs", "find two articles about coral reefs", "open 3 websites about frogs",
        # videos, research, notes, papers
        "open a video about the new Sony camera", "find me a YouTube video about frogs", "research the new Sony camera", "write a paper about frogs", "find a research paper about frogs",
        "open a website about frogs and summarize it", "open a website about frogs, then put it in a new note", "find an article about frogs and read it to me", "open a website about frogs. Then close this tab.",
        "make a website about my dog", "open a new note about the Sony camera",
        # on the screen, or theirs
        "open the page about pricing", "click the article about the heist", "open the about page", "open a website about this", "open an article about that video",
        "open the article about frogs on this page", "show me a page about my order", "open a page on the left", "open a page on Facebook", "open a page on Chrome", "open a page on the Verge", "open a page on Google Docs", "find me an article about frogs on Amazon",
        "what is this website about", "is there a website about frogs", "close the page about frogs",
    ],
)  # fmt: skip
def test_look_alikes(said):
    assert page_about(said) is None, said


@pytest.mark.parametrize("said", ["open a website about moving files on a Mac", "open a website about how to delete a comment", "open a website about MrBeast's latest video",
                                  "open a website about exam questions", "open a website about how to text someone back"])  # fmt: skip
def test_the_topic_is_no_other_job(monkeypatch, said):
    assert not files.about_files(said) and not steps.deletes_comment(said)
    topic = page_about(said).words
    ran = run(monkeypatch, said, [link(f"All {topic}", "https://pages.example/a/1", 200)])  # 28 December: only a page that names it is opened
    assert opened(ran)[0].startswith("https://www.google.com/search?q=") and len(opened(ran)) == 2, ran


def test_the_site_itself_still_opens():
    for said in ("open the Sony website", "go to sony.com", "open Wikipedia"):
        found = instant.match(said, app="Zen", platform="macos")
        assert found is None or found.kind == "open", said
    assert instant.match("go to sony.com", app="Zen", platform="macos").text == "https://sony.com"


def test_a_search_on_a_site_is_still_one():
    assert site_search("find frogs on Wikipedia")
    assert site_search("find an article about frogs on Wikipedia") is None


@pytest.mark.parametrize(("url", "front"), [("https://www.sony.com/", True), ("https://sony.com/en-us/", True), ("https://a.example/index.html", True),
                                             ("https://www.sony.com/alpha", False), ("https://en.wikipedia.org/wiki/Aperture", False), ("https://a.example/?p=12", False)])  # fmt: skip
def test_front_pages(url, front):
    assert front_page(url) == front
