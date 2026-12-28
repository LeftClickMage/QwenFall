"""26 December, the owner: "Research should look at what AI says, and base its response with the AI, then use websites to not only fact
check but add new information that isn't there. Generate a detailed summary, not just a simple 3 bullet points."""

import asyncio
from types import SimpleNamespace
import re
import time
from datetime import date

import pytest

from tantis.brain import research_page as rp

TODAY = date(2026, 12, 26)
SUBJECT = "Aldora K2 kettle"
OVERVIEW = """The Aldora K2 is an electric gooseneck kettle for pour-over coffee that was released on March 4, 2026.
It holds 0.9 liters and heats a full kettle to a boil in about 4 minutes with a 1,200 watt base.
The K2 costs $129 in black and $139 in brushed steel.
Its temperature can be set from 40 to 100 degrees in steps of one degree, and it is held for 60 minutes.
Reviewers praise the slow and even pour of the spout, which makes it easy to wet the grounds.
A common complaint is the lid, which sits loose and lets steam reach the hand.
Aldora gives a warranty of 2 years on the K2."""
BEANPOST = [
    "Menu", "Sign in",
    "We used the Aldora K2 for six weeks in our test kitchen, next to four other kettles.",
    "The Aldora K2 holds 0.9 liters and boiled a full kettle in 4 minutes with its 1,200 watt base.",
    "The temperature of the K2 was off by less than 1 degree in 20 measurements with a probe.",
    "The handle of the K2 has a counterweight of 180 grams, so the full kettle does not tip forward.",
    "The spout of the K2 pours slow and even, which makes it easy to wet all of the grounds.",
    "Aldora sells a spare lid with a tighter seal for $12 since June 2026.",
]  # fmt: skip
KITCHENLAB = [
    "The K2 kettle by Aldora costs $129 in black and $139 in brushed steel at most shops.",
    "Aldora gives a warranty of only 1 year on the K2 in Europe and in America.",
    "The base of the K2 draws 0.4 watts on standby, and its display can be dimmed.",
    "Aldora was founded in 2011 by Mira Tolland, who had repaired espresso machines before.",
    "The K2 beeps when the water is ready, and the sound can be turned off with a long press.",
]
SOURCES = [("beanpost.example", "Aldora K2 review: six weeks", date(2026, 7, 2), BEANPOST), ("kitchenlab.example", "Kettles compared", None, KITCHENLAB)]


class Model:
    """Writes what the facts say; `adds` is a sentence of its own in every part."""

    def __init__(self, adds="", mute=False, slow=0.0, apart="1"):
        self.adds, self.mute, self.slow, self.apart, self.asked = adds, mute, slow, apart, []

    async def stream(self, messages, images=None, max_tokens=0):
        ask = messages[0].content
        self.asked.append(ask)
        await asyncio.sleep(self.slow)
        if self.mute:
            return
        rows = re.findall(r"^\d+\. (.+)$", ask, re.M)
        if ask.startswith("This is text from"):
            text = ask.split("---")[1].strip().splitlines()
            yield "\n".join(f"- {t}" for t in text if len(t) > 40)
        elif ask.startswith("Pairs"):
            yield self.apart
        elif ask.startswith("A page about"):
            yield "What it is: 1, 2\nPrice: 3\nUse: 4, 5, 6"
        else:
            yield " ".join([*(rows[:3] if "two or three" in ask else rows), self.adds])


def page(model, overview=OVERVIEW, sources=SOURCES, stopping=lambda: False, **kw):
    return asyncio.run(rp.write_page(model, SUBJECT, overview, sources, TODAY, stopping, **kw))


def part(p, head):
    return next((body for h, body in p.parts if h == head), "")


def test_a_page_and_not_three_lines():
    p = page(Model())
    assert p.title == SUBJECT and 200 < p.words < 800 and len(p.parts) >= 3 and len(rp.sentences(p.intro)) in (2, 3)
    assert p.text.splitlines()[0] == SUBJECT and "\n\nSources\n" in p.text and "beanpost.example: Aldora K2 review: six weeks (2 July 2026)" in p.text
    assert not re.search(r"^\s*[-*#]", p.text, re.M)


def test_what_the_websites_add_has_its_place_and_their_names():
    added = part(page(Model()), "What the websites add")
    assert "beanpost.example: " in added and "180 grams" in added and "Mira Tolland" in added
    assert "1,200 watt" not in added  # the overview had it


def test_where_a_website_says_otherwise():
    p = page(Model())
    apart = part(p, "Where they disagree")
    assert "2 years" in apart and "kitchenlab.example says" in apart and "1 year" in apart
    assert sum("warranty of 2 years" in body for _, body in p.parts) == 1
    assert not part(page(Model(apart="none")), "Where they disagree")


def test_what_no_website_confirms_is_said_once():
    p = page(Model())
    open_ = part(p, "Not confirmed")
    assert "Only Google's AI Overview says this" in open_ and "loose" in open_ and "$129" not in open_ and "1,200" not in open_
    assert len([h for h, _ in p.parts if h == "Not confirmed"]) == 1
    assert part(page(Model(), sources=[]), "Not confirmed").startswith("No website that I read")


@pytest.mark.parametrize("made_up", [
    "The Aldora K2 kettle costs $149 in brushed steel at most shops.", "The Aldora K2 kettle was released on May 4, 2026 for coffee.",
    "The spout of the K2 kettle was designed by Jonas Hale for coffee.", "The K2 holds 40 liters and heats a full kettle to a boil.",
    "As an AI, I find the slow and even pour of the spout easy.", "Overall, whether you're new to coffee or not, the K2 kettle holds water.",
    "Reviewers do not praise the slow and even pour of the spout.",
])  # fmt: skip
def test_what_is_made_up_does_not_get_in(made_up):
    text = page(Model(adds=made_up)).text
    assert made_up not in text and "Overall" not in text


def test_no_sentence_stands_there_twice():
    p = page(Model())
    said = [s for _, body in [("", p.intro), *p.parts] for s in rp.sentences(body)]
    assert len(said) == len(set(said))


def test_without_an_overview_the_websites_are_all():
    p = page(Model(), overview="")
    assert p.words > 120 and "Google" not in p.text and {h for h, _ in p.parts}.isdisjoint({"What the websites add", "Not confirmed"})


def test_a_model_that_says_nothing_leaves_a_page_of_the_facts():
    p = page(Model(mute=True))
    assert p is not None and p.words > 200 and "$139" in p.text and "180 grams" in p.text


def test_nothing_with_substance_is_no_page():
    assert page(Model(), overview="", sources=[("a.example", "Shop", None, ["Add to cart", "Sale"])]) is None


def test_a_stop_ends_it_in_the_middle_of_an_answer():
    began = time.monotonic()
    assert page(Model(slow=5.0), stopping=lambda: time.monotonic() - began > 0.3) is None and time.monotonic() - began < 1.5


def test_the_time_is_kept():
    began = time.monotonic()
    p = page(Model(slow=1.0), room=3.5)
    assert p is not None and p.words > 200 and time.monotonic() - began < 5.0


def test_calls_are_few():
    model = Model()
    page(model, sources=[(f"{n}{h}", *rest) for n in "abcd" for h, *rest in SOURCES])
    assert len(model.asked) <= 3 + rp.MOST_SOURCES + rp.PARTS


def test_the_bigger_model_writes_it_whole():
    class Big(Model):
        async def stream(self, messages, images=None, max_tokens=0):
            rows = re.findall(r"^\d+\. (.+)$", messages[0].content, re.M)
            yield f"{rows[0]} {rows[1]}\n## Price\n{rows[2]} It was sold 9,000 times in Oslo.\n## Pour and heat\n{' '.join(rows[3:])}"

    small, p = Model(), None
    p = page(small, solver=Big())
    assert [h for h, _ in p.parts][:2] == ["Price", "Pour and heat"] and "Oslo" not in p.text
    assert not [a for a in small.asked if a.startswith(("Write the part", "A page about"))]


def test_what_was_expected_of_a_thing_that_is_out_goes():
    """The owner: "when it researched about the new iPhone, it labeled it as upcoming"."""
    old = ("rumors.example", "Aldora K2: all we know", date(2025, 11, 3), ["The upcoming Aldora K2 is expected to feature a glass body with a wooden handle.", "Aldora is based in Tarrin and has 85 workers in its kettle plant."])
    text = page(Model(), sources=[*SOURCES, old]).text
    assert "upcoming" not in text and "glass body" not in text and "85 workers" in text


def test_typed_with_its_line_breaks():
    lines = page(Model()).lines()
    assert lines[0] == f'type "{SUBJECT}"' and lines[1] == "press return" and all(line.startswith("type ") for line in lines[2:])


@pytest.mark.parametrize(("line", "good"), [
    ("The K2 costs $129 in black and $139 in brushed steel.", True), ("In black the K2 costs $129.", True), ("The K2 costs $129 in brushed steel and $60 in black.", False),
    ("The K2 costs 129 dollars in black at Tolland's.", False), ("The kettle is held for 129 minutes.", False), ("The K2 costs no $129 in black.", False),
])  # fmt: skip
def test_a_sentence_has_to_stand_in_the_facts(line, good):
    assert rp.stands(line, ["The K2 costs $129 in black and $139 in brushed steel.", "Its temperature is held for 60 minutes."], SUBJECT) is good


def test_a_long_text_takes_no_time():
    began = time.monotonic()
    long_ = [f"The K2 number {i} was tested in room {i} by the kettle team of Aldora, and it boiled." for i in range(1500)]
    page(Model(mute=True), sources=[("a.example", "Long", None, long_)] * 5)
    assert time.monotonic() - began < 6


def test_the_number_in_a_name_is_no_number():
    assert rp._numbers("The Orvo 18 runs for 18 hours, the Orvo 18 Max for 21.", "Orvo 18 Max") == {"18", "21"}
    assert rp._numbers("The Orvo 18 has a K2 chip.", "Orvo 18 Max") == set()
    assert not rp.confirms("The Orvo 18 runs for 18 hours.", "The Orvo 18 runs for 12 hours.", "Orvo 18")


# ------------------------------------------------------------------ from the screen: Google's page, then the websites
def browser(monkeypatch, task, overview=True, confirmations=False, mute=False):
    import test_several_websites_dec25 as sw
    from tantis.brain import sources as web
    from tantis.brain import steps

    pages = {"https://beanpost.example/k2": BEANPOST, "https://kitchenlab.example/kettles": KITCHENLAB}
    google = ["Images", "Shopping", *(["AI Overview", *OVERVIEW.split("\n"), "AI can make mistakes, so double-check responses"] if overview else []), "Aldora K2 kettles in the shops of this town, with prices and all that people say of them. " * 4]
    links = [sw.link("Aldora K2 review: six weeks", "https://beanpost.example/k2", 700), sw.link("Kettles compared", "https://kitchenlab.example/kettles", 800)]

    class Google(sw.Browser):
        async def read(self):
            return (google if "google" in self.at else self.texts.get(self.at, [])), []

        async def links(self, _frame):
            return links

        async def _controls_now(self, _frame):
            return links

    async def ask(_provider, prompt, _frame, *_a, **_k):
        return "1, 2" if "Reply with only their numbers" in prompt else ""

    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(web, "LOAD_S", 1.2)
    monkeypatch.setattr(steps.noted, "NO_OVERVIEW_S", 0.5)
    monkeypatch.setattr(steps, "_ask", ask)
    monkeypatch.setattr(web, "_ask", ask)
    page = Google(task, pages)
    page.provider = Model(mute=mute)
    page.provider.brief = True
    page._searched, page.gate.confirmations = "Aldora K2 kettle", confirmations
    end = asyncio.run(page.go())
    return end, sw.opened(page)


def typed(end):
    from tantis.commands import parse_line

    return "".join("\n" if line == "press return" else parse_line(line).args["text"] for line in end.split("\n") if line.startswith("type") or line == "press return")


def test_research_reads_the_overview_and_then_the_websites(monkeypatch):
    end, opened = browser(monkeypatch, "Research the Aldora K2 kettle and put it into a new note")
    note = typed(end)
    assert end.startswith('open "Notes"\npress cmd+n\ntype "Aldora K2 kettle"\npress return\n') and opened == ["https://beanpost.example/k2", "https://kitchenlab.example/kettles"]
    assert "What the websites add\nbeanpost.example: " in note and "gooseneck" in note and "Where they disagree" in note and len(note.split()) > 250
    assert "from Google's AI Overview and 2 websites" in end.split("\n")[-1]


def test_research_without_a_place_is_shown(monkeypatch):
    end, opened = browser(monkeypatch, "Research the Aldora K2 kettle")
    assert end.startswith('answer "Aldora K2 kettle\\n') and end.endswith('done "answered"') and len(opened) == 2


def test_research_for_word_goes_there(monkeypatch):
    monkeypatch.setattr("tantis.brain.destination.installed", lambda: {"microsoft word": "/x", "word": "/x"})
    end, _ = browser(monkeypatch, "Research the Aldora K2 kettle and put it into a Word document")
    assert end.startswith('open "Microsoft Word"\nwait ') and "new Word document" in end.split("\n")[-1]


def test_research_with_confirmations_keeps_its_lines(monkeypatch):
    end, _ = browser(monkeypatch, "Research the Aldora K2 kettle and put it into a new note", confirmations=True)
    assert "press return" not in end and typed(end).count("\n") > 10 and sum(line.startswith("type ") for line in end.split("\n")) <= 3


def test_without_an_overview_the_websites_are_read_all_the_same(monkeypatch):
    end, opened = browser(monkeypatch, "Research the Aldora K2 kettle and put it into a new note", overview=False)
    assert len(opened) == 2 and "Google" not in typed(end) and "180 grams" in end


def test_websites_alone_when_they_are_asked_for(monkeypatch):
    end, opened = browser(monkeypatch, "Use a few websites to research the Aldora K2 kettle and put it into a new note")
    assert len(opened) == 2 and "gooseneck" not in end and "What the websites add" not in end


def test_the_name_as_the_pages_have_it():
    text = "The BRYMO Arc 2 is a lamp. BRYMO sells it, and the desk is not included."
    assert rp.spelled("Brimo desk lamp", text) == "BRYMO desk lamp" and rp.spelled("history of lamps", text) == "history of lamps"


def test_a_shop_that_sells_it_says_that_it_is_out():
    """The real cause of "upcoming": the shop's own page was opened, and counted for nothing."""
    from tantis.brain.sources import Source

    shop = Source("Buy Orvo 18 Pro Max", "https://orvo.example/shop/buy-phone/orvo-18-pro-max")
    said = ["The upcoming Orvo 18 Pro Max is expected to get a larger battery of 5,200 units.", "The Orvo 18e gets a screen of 6.1 inches and only one camera on its back.",
            "The Orvo 18 Pro Max has a frame of titanium and weighs 226 grams.", "The camera of the Orvo 18 Pro Max takes pictures with 48 megapixels on all of its three lenses.",
            "The Orvo 18 Pro Max charges to half of its battery in 20 minutes with a charger of 40 watts.", "The Orvo 18 Pro Max comes in four colors, and the smallest one holds 256 gigabytes."]  # fmt: skip
    row = [("news.example", "Orvo 18 Pro Max", date(2026, 12, 20), said)]
    text = asyncio.run(rp.write_page(Model(mute=True), "Orvo 18 Pro Max", "", row, TODAY, lambda: False, known=[shop])).text
    assert "upcoming" not in text and "18e" not in text and "226 grams" in text


# ------------------------------------------------------------------ "this topic"
def session(front="", app="Zen", last=None):
    from types import SimpleNamespace

    from tantis.server.session import Session

    s = SimpleNamespace(last_topic=last, clock=SimpleNamespace(now=lambda: 100.0), target_app=None, windows_open=lambda: [SimpleNamespace(app=app, called=front)] if front else [])
    s.topic_now = lambda: Session.topic_now(s)
    return s, lambda text: Session.on_topic(s, text)


def test_this_topic_is_the_last_one_or_the_page_in_front():
    from tantis.brain.research_paper import PaperError

    s, on_topic = session("(3) Frogs of the Amazon - YouTube")
    assert on_topic("Research this topic and put it into a new note") == "Research Frogs of the Amazon and put it into a new note"
    assert on_topic("Generate a research paper on this topic in Word") == "Generate a research paper on Frogs of the Amazon in Word"
    assert on_topic("Research black holes") == "Research black holes" and s.last_topic[1] == "black holes"
    assert on_topic("Generate a research paper on this topic") == "Generate a research paper on black holes"
    assert session("Start Page", last=(-9000.0, "tides"))[1]("scroll down") == "scroll down"
    for front, app in (("Start Page", "Safari"), ("", ""), ("My diary", "Notes")):
        with pytest.raises(PaperError, match="Research what"):
            session(front, app)[1]("Research this topic")


@pytest.mark.parametrize(("there", "why"), [("ok", ""), ("out", "You are not signed in")])
def test_research_into_google_docs(monkeypatch, tmp_path, there, why):
    """27 December: without Word it is Google Docs, and without that a note."""
    from tantis.brain import destination, steps

    put = []

    class Docs:
        async def fill(self, page, _stopping):
            put.append(page)
            return why and f"{why} to Google."

    monkeypatch.setattr(destination, "installed", lambda: {"notes": "/n"})
    monkeypatch.setattr(destination, "google_docs", lambda _brain: Docs())
    monkeypatch.setattr(steps, "Path", SimpleNamespace(home=lambda: tmp_path))
    (tmp_path / "Documents").mkdir()
    end, _ = browser(monkeypatch, "Research the Aldora K2 kettle and put it into a Word document")
    [file] = (tmp_path / "Documents").glob("*.docx")
    assert put[0].startswith("<h1>Aldora K2 kettle</h1>") and "<h2>" in put[0] and "gooseneck" in put[0] and file.name == "Aldora K2 kettle.docx"
    if why:
        assert end.startswith('open "Notes"\npress cmd+n\n') and "Word is not on this Mac" in end.split("\n")[-1] and why in end.split("\n")[-1]
    else:
        assert end.startswith('done "It is in a new Google Docs document') and "\n" not in end
