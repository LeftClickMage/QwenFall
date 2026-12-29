"""26 December, the owner: "if I say generate a research PAPER on this topic, go all out, and use GPT OSS to generate a full on
research paper inside of whatever the user says." A model that lies now and then writes about a lamp that does not exist."""

import asyncio
import random
import re
import subprocess
import sys
import time
import zipfile
from datetime import date
from types import SimpleNamespace
from xml.dom import minidom

import pytest

from tantis.brain import research_paper as rp

SUBJECT = "the Velora moss lamp"
TODAY = date(2026, 12, 26)
THINGS = "housing bracket ballast lens hinge timer filter gasket spindle reflector cable socket casing nozzle dimmer shutter membrane grille lever valve".split()
DOES = "absorbs scatters regulates protects divides cools carries softens measures balances shields filters warms stretches dampens guides locks repels drains anchors".split()
WHAT = "moisture daylight vapour noise pollen dust heat pressure glare current resin soil mist oxygen vibration algae mineral shadow foam nectar".split()
WHERE = "greenhouses libraries kitchens workshops corridors hospitals theatres laboratories stables basements museums classrooms ferries bakeries chapels archives garages lofts pantries verandas".split()
WHY = "inspectors gardeners plumbers curators nurses carpenters archivists bakers sailors teachers engineers botanists cleaners architects librarians mechanics painters chemists farmers tailors".split()


def pages(count=8, lines=26):
    dice, out = random.Random(4), []
    for n in range(count):
        texts = ["Menu", "Subscribe to our newsletter and accept all cookies to go on reading this page now."]
        for _ in range(lines):
            a, b, c, d, e = (dice.choice(x) for x in (THINGS, DOES, WHAT, WHERE, WHY))
            a2, c2, d2 = dice.choice(THINGS), dice.choice(WHAT), dice.choice(WHERE)
            texts.append(f"The {a} of the lamp {b} {c} and {c2} in {d}, which {e} measured at {dice.randint(11, 990)} units beside the {a2} near {d2}.")
        out.append((f"site{n}.example", f"Moss lamps, part {n}", f"https://site{n}.example/lamp", date(2026, 1 + n, 5), texts))
    return out


class Model:
    """Copies from the passages that it is shown, and puts `lies` between them."""

    def __init__(self, lies=(), better="none", delay=0.0, outline=None, silent=False):
        self.lies, self.better, self.delay, self.outline, self.silent = list(lies), better, delay, outline, silent
        self.asked, self.told = [], set()

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        prompt = messages[-1].content
        self.asked.append(prompt)
        await asyncio.sleep(self.delay)
        if self.silent:
            return
        if prompt.startswith("You plan"):
            yield self.outline or "TITLE: The Moss Lamp in Daily Use\n" + "\n".join(f"{i}. {h} | {c}" for i, (h, c) in enumerate([
                ("Housing and Lens", "housing, lens, hinge"), ("Light and Moisture", "moisture, daylight, vapour"), ("Where It Stands", "greenhouses, libraries, kitchens"),
                ("Who Uses It", "inspectors, gardeners, plumbers"), ("Measured Values", "units, pressure, heat")], 1))  # fmt: skip
        elif prompt.startswith("These sentences"):
            yield "\n".join(f"{n}. {self.better}" for n in re.findall(r"^(\d+)\. ", prompt.split("Passages")[0], re.M))
        elif prompt.startswith("This is a research paper"):
            text = re.findall(r"The \w+ of the lamp[^.]+\.", prompt)
            yield "The lamp sold 88,000 times in 1912. " + " ".join(re.sub(r"\s*\[\d+\]", "", s) for s in text[:7])
        else:
            # The whole conversation is before it: the passages of this request first, then those of the ones before.
            out, page, asked = [], 0, [m.content for m in reversed(messages) if m.role == "user" and "Passages from the pages" in m.content]
            for line in "\n".join(x.split("Passages from the pages")[1] for x in asked).splitlines():
                if m := re.match(r"\[(\d+)\] ", line):
                    page = m[1]
                elif line.startswith("- "):
                    for s in rp.sentences(line[2:]):
                        if s not in self.told and len(out) < 14:
                            self.told.add(s)
                            out.append(f"{s[:-1]}.\u3010{page}\u2020L3\u3011" if len(out) % 2 else f"{s[:-1]} [{page}].")
            out[3:3] = self.lies
            half = len(out) // 2
            yield " ".join(out[:half]) + "\n\n" + " ".join(out[half:])


def written(model, sources=None, **more):
    said = []
    made = asyncio.run(rp.write_paper(model, SUBJECT, more.pop("overview", ""), sources or pages(), TODAY, more.pop("stopping", lambda: False), said.append))
    return made, said


@pytest.fixture(scope="module")
def paper():
    lies = [
        "The Velora lamp was invented in 1874 by the brothers Quillfeather [1].", "Gardeners call it \u201cthe best lamp that was ever made\u201d [2].",
        "The housing of the lamp absorbs moisture for 7,777 days [42].", "Prices rose sharply after the war because copper was rare [3].",
    ]  # fmt: skip
    model = Model(lies)
    made, said = written(model, overview="The Velora lamp costs $31,337.")
    return made, said, model


def test_a_whole_paper(paper):
    made, said, _ = paper
    assert made.title == "The Moss Lamp in Daily Use"
    assert [s.heading for s in made.sections][0] == "Introduction" and [s.heading for s in made.sections][-2:] == ["Discussion", "Conclusion"]
    assert len(made.sections) == 8 and rp.SHORTEST <= made.words <= rp.LONGEST, made.words
    assert 40 <= len(made.abstract.split()) <= 200
    assert said[0] == "Planning the paper" and said[1].endswith("1 of 8") and any(x.endswith(", 3 of 8") or x == "Writing section 3 of 8" for x in said) and "Writing the introduction, 6 of 8" in said and said[-2:] == ["Writing the abstract", "Reading it through once more"]


def test_nothing_in_it_that_no_page_says(paper):
    made, _, model = paper
    text = made.text
    assert not re.search(r"1874|Quillfeather|best lamp|\[42\]|7,777|copper|88,000|1912|31,337|cookies|\u3010", text) and made.dropped
    assert "31,337" in model.asked[0] and not any("31,337" in p for p in model.asked[1:])  # the overview is for the plan alone


def test_each_citation_is_of_the_page_that_says_it(paper):
    made, _, _ = paper
    by_url = {url: " ".join(texts) for _, _, url, _, texts in pages()}
    seen = 0
    for s in made.sections:
        for line in rp.sentences(" ".join(s.paragraphs)):
            for n in rp._CITE.findall(line):
                ref = made.references[int(n) - 1]
                assert ref.n == int(n) and rp._CITE.sub("", line).replace(" .", ".") in by_url[ref.url], line
                seen += 1
    assert seen > 60


def test_the_references_are_the_pages_that_were_read(paper):
    made, _, _ = paper
    cited = {int(n) for s in made.sections for p in s.paragraphs for n in rp._CITE.findall(p)}
    assert [r.n for r in made.references] == sorted(cited) and {r.url for r in made.references} <= {p[2] for p in pages()}
    assert re.fullmatch(r"\[1\] \u201cMoss lamps, part \d\.\u201d site\d\.example\. \w+ 5, 2026\. Accessed December 26, 2026\. https://site\d\.example/lamp", made.entry(made.references[0]))


def test_no_sentence_twice(paper):
    made, _, _ = paper
    lines = [rp._CITE.sub("", x) for s in made.sections if s.heading != "Conclusion" for x in rp.sentences(" ".join(s.paragraphs))]
    assert len(lines) == len(set(lines))


PAGES = rp._pages([
    ("a.example", "Lamp test", "https://a.example/1", "2026-09-10", ["The Velora lamp weighs 48 grams and shines for nine hours on one charge, says the maker Hallbrook.", "In the same test the lamp won 5 awards and had 4 nominations at the fair in Oslo." + " It was bright and quiet during the whole of the long evening." * 4]),
    ("b.example", "Moss facts", "https://b.example/2", None, ["Moss grows slowly in the lamp and needs 200 millilitres of water every month to stay green.", "\u201cIt is a garden that you can switch off,\u201d the designer told visitors in March 2025." + " The glass keeps the moss damp and lets the light through evenly." * 4]),
])  # fmt: skip


@pytest.mark.parametrize(("said", "gets"), [
    ("The Velora lamp weighs 48 grams and shines for nine hours [1].", "The Velora lamp weighs 48 grams and shines for nine hours [1]."),
    ("The lamp weighs 48 grams and shines for 9 hours on a charge [2].", "The lamp weighs 48 grams and shines for 9 hours on a charge [1]."),  # the wrong page was named
    ("The lamp weighs 48 grams and shines nine hours on a charge.", "The lamp weighs 48 grams and shines nine hours on a charge [1]."),
    ("The moss in it needs 200 millilitres of water every month [1][2].", "The moss in it needs 200 millilitres of water every month [2]."),
    ("The lamp weighs 84 grams and shines for nine hours [1].", ""),
    ("The lamp weighs 48 grams and shines for ninety hours [1].", ""),
    ("The moss needs 48 millilitres of water every month [2].", ""),
    ("The Velora lamp weighs 48 grams, says the maker Brookhall [1].", ""),
    ("The designer told visitors in June 2025 that it is a garden [2].", ""),
    ("The designer calls it \u201ca garden that you can switch off\u201d [2].", "The designer calls it \u201ca garden that you can switch off\u201d [2]."),
    ("The designer calls the lamp \u201ca garden for every city flat\u201d [2].", ""),
    ("Economists doubt that tariffs will help exporters next winter [1].", ""),
    ("The lamp weighs", ""),
])  # fmt: skip
def test_what_a_page_bears_out(said, gets):
    assert rp._Judge(PAGES, SUBJECT).judge(rp._plain(said)) == gets


def test_a_sentence_that_fails_is_written_once_more():
    good = "The housing gets a mean value of 77 units in the test of the lamp in cellars [1]"
    model = Model(["The housing gets a mean value of 99 units in the test of the lamp in cellars [1]."], better=good + ".")
    src = pages()
    src[0][4].append("In cellars the housing of the lamp gets a mean value of 77 units in the test.")
    made, _ = written(model, src)
    assert "a mean value of 77 units" in made.text and "99 units" not in made.text


def test_a_stop_ends_it_at_once():
    model, began = Model(delay=30), time.monotonic()
    made, _ = written(model, stopping=lambda: time.monotonic() - began > 0.3)
    assert made is None and time.monotonic() - began < 2


def test_what_is_said_when_there_is_no_paper():
    for solver, sources, why in ((None, pages(), "ollama pull gpt-oss:20b"), (Model(), pages(1), "Only one page"), (Model(silent=True), pages(), "did not answer")):
        with pytest.raises(rp.PaperError, match=why):
            written(solver, sources)


def test_a_plan_that_is_none_and_a_slow_model(monkeypatch):
    made, _ = written(Model(outline="Sure! Here is a plan."))
    assert made.title == "The Velora moss lamp" and made.sections[1].heading in [h for h, _ in rp._USUAL]
    monkeypatch.setattr(rp, "CALL_S", 0.3)
    began = time.monotonic()
    with pytest.raises(rp.PaperError):
        written(Model(delay=30))
    assert time.monotonic() - began < 3


def test_only_the_outline_is_thought_about_longer():
    levels = []

    class Thinks(Model):
        reasoning_effort = "low"

        async def stream(self, messages, **more):
            levels.append((messages[-1].content.startswith("You plan"), self.reasoning_effort))
            async for chunk in super().stream(messages, **more):
                yield chunk

    model = Thinks()
    assert written(model) is not None
    assert levels[0] == (True, "medium") and len(levels) > 5
    assert {level for plans, level in levels if not plans} == {"low"} and model.reasoning_effort == "low"


def test_the_same_page_and_empty_ones_count_once():
    src = pages(2)
    got = rp._pages([*src, src[0], ("c.example", "Empty", "https://c.example", None, ["Loading"]), ("d.example", "File", "file:///etc/hosts", None, src[0][4])])
    assert [p.ref.host for p in got] == ["site0.example", "site1.example"]


# ------------------------------------------------------------------ into a document
SMALL = rp.Paper("Lamps & <Moss>: A/B", "Short.", [rp.Section("Light", ["It is 5 < 6 & bright [1]."])], [rp.Reference(1, "A \u201cpage\u201d", "a.example", "https://a.example/?q=1&b=2")], "December 26, 2026")


def test_the_word_document(tmp_path):
    first, second = rp._new_file(SMALL, tmp_path), rp._new_file(SMALL, tmp_path)
    assert first.name == "Lamps & Moss A B.docx" and second.name == "Lamps & Moss A B 2.docx"
    with zipfile.ZipFile(first) as z:
        parts = {n: minidom.parseString(z.read(n)) for n in z.namelist()}
    styles = [e.getAttribute("w:val") for e in parts["word/document.xml"].getElementsByTagName("w:pStyle")]
    assert styles == ["Title", "Subtitle", "AbstractHead", "Abstract", "Heading1", "Normal", "RefHead", "Reference"]
    links = [e.getAttribute("Target") for e in parts["word/_rels/document.xml.rels"].getElementsByTagName("Relationship")]
    assert "https://a.example/?q=1&b=2" in links
    if sys.platform == "darwin":  # Apple's own reader takes it
        out = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(first)], capture_output=True, text=True, timeout=60).stdout
        assert "Lamps & <Moss>: A/B" in out and "It is 5 < 6 & bright [1]." in out


@pytest.fixture
def mac(monkeypatch):
    ran, answers = [], []

    def run(args, **_):
        ran.append(args)
        return SimpleNamespace(returncode=answers.pop(0) if answers else 0)

    monkeypatch.setattr(rp, "subprocess", SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(rp, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr("tantis.brain.destination.installed", lambda: {"microsoft word": "/x", "word": "/x", "notes": "/y"})
    return ran, answers


def test_where_it_goes(mac, tmp_path):
    ran, answers = mac
    assert "open in Microsoft Word" in rp.place("Word", SMALL, tmp_path) and ran[-1][:3] == ["/usr/bin/open", "-b", "com.microsoft.Word"]
    assert "open in Microsoft Word" in rp.place("", SMALL, tmp_path)  # no app named: Word
    said = rp.place("Notes", SMALL, tmp_path)
    assert "in a new note" in said and "make new note" in ran[-1][2] and ran[-1][3].startswith("<h1>Lamps &amp; &lt;Moss&gt;: A/B</h1>")
    assert "Pages is not on this Mac" in (said := rp.place("Pages", SMALL, tmp_path)) and "open in Microsoft Word" in said
    answers.append(1)  # macOS says no to Notes
    said = rp.place("Notes", SMALL, tmp_path)
    assert "in Documents" in said and "Automation" in said and len(list(tmp_path.glob("*.docx"))) == 4


def test_it_does_not_come_in_front_of_what_the_user_types(mac, tmp_path, monkeypatch):
    """27 December: the Mac is the user's while the paper is written, so its window must not take their keys."""
    ran, _ = mac
    rp.place("Notes", SMALL, tmp_path)
    assert "activate" in ran[-1][2] and "show theNote" in ran[-1][2]
    monkeypatch.setattr("tantis.fronting.in_use", lambda: True)
    assert "open in Microsoft Word" in rp.place("Word", SMALL, tmp_path) and ran[-1][:4] == ["/usr/bin/open", "-g", "-b", "com.microsoft.Word"]
    assert "in a new note" in rp.place("Notes", SMALL, tmp_path)
    assert "make new note" in ran[-1][2] and "activate" not in ran[-1][2] and "show" not in ran[-1][2] and ran[-1][2].endswith("end tell\nend run")


def test_the_same_by_the_keyboard(mac):
    lines = rp.lines_for("Word", SMALL)
    assert lines[:2] == ['open "Microsoft Word"', "press cmd+n"] and lines[2].startswith('type "Lamps') and lines[-1].startswith("done ")
    assert rp.lines_for("", SMALL)[0] == 'open "Microsoft Word"' and rp.lines_for("Notes", SMALL)[0] == 'open "Notes"'


# ------------------------------------------------------------------ on the screen
SHOP = "\n".join([
    "Sort By Relevance $500-$999.99 $1,000-$1,999.99 In stock only, please select all that apply to you.",
    "Velora Moss Lamp Body Add To Cart $375/mo suggested payments with 12 month special financing.",
    "The Velora Moss Lamp is a lamp with 33 leaves and a green stem, and it comes with a bag.",
    "Eligible for FREE 1-3 Day Shipping, and with each lamp a bag and a cable are packed.",
])  # fmt: skip


class Screen(rp.PaperSteps):
    async def _results_in_front(self, exact=False):
        return True

    def __init__(self, found, empty=(), stop=False, shops=(), kind="research paper"):
        self.found, self.empty, self.stop, self.shops = found, set(empty), stop, shops
        self.cfg, self.clock, self._started = SimpleNamespace(guide=False, dry_run=False, max_seconds=rp.PAPER_S), SimpleNamespace(now=lambda: 0), 0
        self.ring, self.whole_page, self.provider, self._sources = SimpleNamespace(newest=lambda: None), None, None, None
        self.labels, self.unfolded = [], False
        self.paper = rp.PaperWork(SUBJECT, "Word", self.labels.append, kind)

    async def page_text(self):
        return ["Published May 3, 2026", "Text"], []

    async def _ai_overview(self):
        if not self.unfolded:
            self.unfolded = True
            return 'click 5 5 "Show more"', ""
        return "", "The lamp is green."

    async def _page_sentences(self):
        if self._sources.now.host in self.shops:
            return SHOP
        return "" if self._sources.now.host in self.empty else "\n".join(pages(1)[0][4][2:])

    async def _controls_now(self, _frame):
        some = self.found[: 5 if self.paper.searches == 1 else None]
        return [{"role": "AXLink", "title": f"Everything about lamps {h}", "url": f"https://{h}/lamp", "x": 9, "y": i, "w": 9, "h": 9} for i, h in enumerate(some)]

    def frontmost_app(self):
        return "Safari"

    def _stopping(self):
        return self.stop

    def _fresh_step(self):
        pass

    def _log(self, *_a, **_k):
        pass

    def go(self):
        out = []
        while len(out) < 40 and (line := asyncio.run(self._paper_step())):
            out.append(line)
        return out


@pytest.fixture
def quick(monkeypatch):
    async def same(_provider, _task, links):
        return links

    async def nothing(_s):
        return None

    monkeypatch.setattr(rp.web, "in_order", same)
    monkeypatch.setattr(rp, "asyncio", SimpleNamespace(**{**vars(asyncio), "sleep": nothing}))


def test_the_pages_are_opened_and_read(quick):
    screen = Screen([f"s{i}.example" for i in range(20)], empty=["s1.example"])
    lines = screen.go()
    assert lines[:3] == ['open "https://www.google.com/search?q=the+Velora+moss+lamp"', 'click 5 5 "Show more"', 'open "https://s0.example/lamp"']
    assert lines[-1] == 'done "Read 8 pages for the paper"' and sum("google" in x for x in lines) == 2  # the first search had five
    assert len({r[0] for r in screen.paper.read}) == 8 and screen.paper.read[0][3] == "May 3, 2026" and screen.paper.overview
    assert screen.labels[0] == "Reading 1 of 8" and screen.labels[-1] == "Reading 8 of 8"
    assert screen.go() == []


def test_shops_are_no_sources(quick):
    """28 December: a summary of Sony cameras from three shops, a form and a forum had nothing in it that held."""
    shops = [f"s{i}.example" for i in range(4)]
    screen = Screen([f"s{i}.example" for i in range(12)], shops=shops, kind="summary")
    lines = screen.go()
    assert [x for x in lines if "google" in x][1] == 'open "https://www.google.com/search?q=the+Velora+moss+lamp+explained"'
    assert lines.index('open "https://www.google.com/search?q=the+Velora+moss+lamp+explained"') == 4  # after two of them, not after all
    assert not {r[0] for r in screen.paper.read} & set(shops) and len(screen.paper.read) == 5
    opened = [x for x in lines if ".example/" in x]
    assert len(opened) == len(set(opened))  # none a second time


def test_shops_are_better_than_nothing(quick):
    screen = Screen([f"s{i}.example" for i in range(9)], shops=[f"s{i}.example" for i in range(9)], kind="summary")
    assert screen.go()[-1] == 'done "Read 3 pages for the summary"' and len(screen.paper.read) == 3


FACT = "The lamp was built in 1901 by a watchmaker from the coast, and it held for ninety years."


@pytest.mark.parametrize(("lines", "little"), [
    (SHOP.splitlines(), True),
    ([FACT.replace("1901", str(1901 + i)) for i in range(12)], False),
    ([FACT.replace("1901", str(1901 + i)) for i in range(5)], True),
    ([FACT.replace("in 1901", f"for ${i} billion in 1901") for i in range(1, 13)], False),  # sums are no prices
    ([FACT.replace("1901", str(1901 + i)) for i in range(12)] + ["Add To Cart now, with free shipping on all lamps."] * 4, True),
    ([f"La l\u00e1mpara fue construida en {1901 + i} por un relojero de la costa y dur\u00f3 noventa a\u00f1os." for i in range(5)], False),  # not judged
])  # fmt: skip
def test_pages_that_tell_little(lines, little):
    assert rp.web.tells_little(lines) is little


def test_a_stop_and_no_pages(quick):
    assert Screen([], stop=True).go() == []
    assert Screen([]).go()[-1].startswith('say "I found too few pages')


def test_from_the_pages_to_the_note(mac):
    work = rp.PaperWork(SUBJECT, "Notes", read=pages())
    said = asyncio.run(rp.finish(work, Model(), TODAY, lambda: False))
    assert re.fullmatch(r"The research paper is in a new note \([\d,]+ words, [78] sources\)\.", said), said


# ------------------------------------------------------------------ the paper on the Panama Canal, 27 December
@pytest.mark.parametrize(("said", "want"), [
    ("Jan 21, 2025", "January 21, 2025"), ("September 20 2017", "September 20, 2017"), ("15 Aug 2014", "August 15, 2014"), ("2026-04-30", "April 30, 2026"), ("Updated in spring", "Updated in spring"),
])  # fmt: skip
def test_one_way_to_write_the_day_of_a_page(said, want):
    assert rp._day(said) == want


@pytest.mark.parametrize(("said", "want"), [
    ("George Washington Goethals, who directed the excavation of a mountain range and the dams [1].", ""),
    ("The Chagres River, which was dammed, feeds the locks [1].", "The Chagres River, which was dammed, feeds the locks [1]."),
    ("The dam took 240 million cubic yards of rock, a volume that underpinned the integrity of the walls [1].", "The dam took 240 million cubic yards of rock [1]."),
])  # fmt: skip
def test_half_sentences_and_tails_go(said, want):
    assert rp._lean(said) == want


def test_a_rank_ends_no_sentence():
    assert len(rp.sentences("It was overseen by Lt. Col. George Goethals from 1907. He finished it.")) == 2


def test_a_fact_that_no_page_says_does_not_stay_without_a_number():
    judge = rp._Judge(PAGES, SUBJECT)
    names = next(s for p in PAGES for s, *_ in p.sentences)
    assert judge.judge(names)  # it is found on its page
    assert not judge.judge("The French Navy had laid the housing of the lamp in greenhouses and libraries.")


def test_the_discussion_gets_what_the_pages_disagree_on():
    two = rp._pages([
        ("a.org", "The canal", "https://a.org/x", None, ["The canal cost the United States $375 million and took ten years to build. " + "Ships wait in the bay until a lock is free for them. " * 12]),
        ("b.org", "The locks", "https://b.org/x", None, ["To build the canal took ten years and cost the United States $350 million in all. " + "Rain fills the lake above the locks in most months of the year. " * 12]),
    ])  # fmt: skip
    w = rp._Writer(Model(), "the Panama Canal", "", two, TODAY, lambda: False, None)
    assert "$375 million" in w.apart() and "$350 million" in w.apart() and "[1] / " in w.apart()
    assert w.apart().count("\n- ") == 1


def test_a_number_of_something_else_is_not_taken():
    page = rp._pages([("a.org", "Building the canal", "https://a.org/x", None, [
        "A lock is a chamber that lifts ships above sea level. In the middle of the isthmus, the mountains are more than 295 feet high and almost 7 miles wide. The builders blasted much rock. "
        + "Water flows from the lake into the locks and raises ships 85 feet to its surface. " + "Rain fills the lake in most months of the year and the forest keeps it clean. " * 10])])  # fmt: skip
    judge = rp._Judge(page, "the Panama Canal")
    assert not judge.judge("The locks lift ships 295 feet to the surface of the lake [1].")
    assert judge.judge("The locks raise ships 85 feet to the surface of the lake [1].")


def test_money_has_one_look():
    assert rp._plain("It cost 350 million USD, or $11 billion USD today.") == "It cost $350 million, or $11 billion today."


# ------------------------------------------------------------------ the sixth round, 27 December, evening
def test_a_year_in_brackets_is_a_year():
    assert rp._plain("A second attempt began in [1894] and failed by [1899] [4].") == "A second attempt began in 1894 and failed by 1899 [4]."


MONEY = "Transit fees of the Panama Canal generated $4.8 billion for Panama in 2023, 4 percent of its gross domestic product."


@pytest.mark.parametrize(("said", "want"), [
    ("In 2023 the fees of the Panama Canal brought $4.8 billion to Panama, 4 percent of the product of the country.", True),
    ("In 2024 the fees of the Panama Canal brought $4.9 billion to Panama, 4 percent of the product of the country.", False),
    ("The fees of the Panama Canal paid for new locks.", False),
])  # fmt: skip
def test_the_same_figures_are_told_once(said, want):
    assert rp._figures_told(said, MONEY, set()) is want


@pytest.mark.parametrize(("said", "want"), [
    ("The American redesign of the canal shifted from a sea-level cut to a lock system, a decision that came from the 295-foot mountains [6].", "The American redesign of the canal shifted from a sea-level cut to a lock system [6]."),
    ("The deputy chief engineer of the Isthmian Canal Commission, John Stevens, led 40 men [6].", ""),
    ("Despite the loss of control over the whole canal zone, which ended in 1999, ships were seen [6].", ""),
    ("It cost $40 million, a sum that was paid in 1902 [6].", ""),
])  # fmt: skip
def test_what_comes_before_the_told_figures_stays(said, want):
    assert rp._head(said) == want


def test_the_longer_of_two_sentences_stays():
    short = "Noriega declared war on the United States on December 15, 1989."
    assert rp._within(short, "The treaty of 1977 was challenged when Manuel Noriega declared war on the United States on December 15, 1989.")
    assert not rp._within(short, "The United States invaded Panama on December 20, 1989.")


def test_a_discussion_sets_pages_side_by_side():
    assert rp._weighs("The cost is given as $375 million [7] and as $350 million [1].")
    assert not rp._weighs("The treaty was signed in 1977 and ratified by the Senate in 1978 [2].")


def test_an_agreement_needs_two_pages():
    assert rp._AGREE.search("The death toll figure is consistent across both accounts.")
    assert rp._ACCOUNT.search("Another account states that de Lesseps directed the works [4].")
    assert not rp._AGREE.search("Both oceans are linked by the canal [4].")


def test_a_long_paragraph_is_read_to_its_end():
    long = "Diffraction costs sharpness at small apertures.Lens makers know this well. " + "The light bends at the edge of the blades and spreads out. " * 40 + "The last sentence of the page names the Airy disk."
    got = rp._passages([long])
    assert "apertures. Lens" in got[0] and got[-1].endswith("names the Airy disk.")
    assert all(len(p) <= 1100 and p.endswith(".") for p in got)


@pytest.mark.parametrize(("old", "new", "taken"), [
    ("Too wide opens cause aberrations [3].", "Apertures that are too wide cause aberrations [3].", True),
    ("Kid Ory born in La Place, Louisiana, led the Woodland Band from 1907 [2].", "Kid Ory, born in La Place, Louisiana, led the Woodland Band from 1907 [2].", True),
    ("The sensor allows handhold shooting without noticeable shake on long days [4].", "The sensor allows handheld shooting without noticeable shake on long days [4].", True),
    ("The sensor allows handheld shooting without noticeable shake on long days [4].", "The sensor allows handheld shooting with noticeable shake on long days [4].", False),
    ("Kid Ory born in La Place led the Woodland Band from 1907 [2].", "Kid Ory, born in La Place, led the Woodland Band from 1908 [2].", False),
    ("Kid Ory born in La Place led the Woodland Band from 1907 [2].", "Kid Ory, born in La Place, led the Woodland Band from 1907 [3].", False),
    ("He born in La Place led the Woodland Band from 1907 [2].", "Edward Ory, born in La Place, led the Woodland Band from 1907 [2].", False),
])  # fmt: skip
def test_the_copy_editor_changes_only_the_wording(old, new, taken):
    assert rp._same_facts(old, new) is taken


def test_the_copy_editor_puts_it_where_it_stood():
    class Editor(Model):
        async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
            yield "2. Kid Ory, born in La Place, led the Woodland Band from 1907 [2].\n1. Jazz was invented in 1700 [1]."

    w = rp._Writer(Editor(), "the history of jazz", "", PAGES, TODAY, lambda: False, None)
    text = "Jazz came from New Orleans [1]. Kid Ory born in La Place led the Woodland Band from 1907 [2]. Then came swing [1]."
    assert asyncio.run(w.polish(["", text])) == ["", "Jazz came from New Orleans [1]. Kid Ory, born in La Place, led the Woodland Band from 1907 [2]. Then came swing [1]."]


def test_an_old_page_does_not_say_what_is_so_now():
    said = "The recorder for the raw output of the camera is currently not sold in any shop."
    for when, good in (("June 8, 2021", False), (None, False), ("November 2, 2026", True)):
        judge = rp._Judge(rp._pages([("a.org", "The camera", "https://a.org/x", when, [said + " " + "The grip of the camera is made of rubber and feels firm in the hand. " * 12])]), "the camera")
        judge.year = 2026
        assert bool(judge.judge(said[:-1] + " [1].")) is good, when


def test_what_two_sentences_said_is_not_told_as_a_third():
    before = ["Enslaved people gathered in Congo Square, where dances and call-and-response chants were performed.", "The Mardi Gras Indians used drumming and chanting that were reminiscent of West African and Caribbean music.", "Bolden formed a band in 1895."]
    names = set().union(*map(rp._names, before))
    assert rp._told_in_some("In Congo Square the chants and drumming were reminiscent of West African and Caribbean music.", before, names)
    assert not rp._told_in_some("In Congo Square the chants and drumming of 1819 were reminiscent of West African and Caribbean music.", before, names)


# ------------------------------------------------- the paper on the Webb telescope, 27 December
def test_one_galaxy_has_one_date():
    old, own = "The GLASS-z13 survey identified a galaxy at a redshift of 13, placing it only 300 million years after the Big Bang.", {"webb"}
    assert rp._clashes("GLASS-z13 survey identified a galaxy at redshift 13, seen 400 million years after the Big Bang.", old, own)
    assert not rp._clashes("GLASS-z13 survey identified a galaxy at redshift 13, seen 300 million years after the Big Bang.", old, own)
    assert not rp._clashes("The galaxy UHZ1 has a black hole and dates to 800 million years after the Big Bang.", old, own)


@pytest.mark.parametrize(("said", "want"), [
    ("It imaged a plume of water from Enceladus, demonstrating its capacity to study icy bodies [5].", "It imaged a plume of water from Enceladus [5]."),
    ("It imaged a ring of water around Saturn, a phenomenon that highlights JWST\u2019s capacity to study active ice in icy bodies [5].", "It imaged a ring of water around Saturn [5]."),
    ("The dose fell by half, showing that the effect depends on the time [2].", "The dose fell by half, showing that the effect depends on the time [2]."),
    ("These discoveries collectively extend the observable frontier of the cosmic dawn.", ""),
    ("The detection of a \u201cCosmic Vine\u201d of twenty connected galaxies formed when the universe was 830 million years old [2].", "A \u201cCosmic Vine\u201d of twenty connected galaxies formed when the universe was 830 million years old [2]."),
    ("The detection of a chain of twenty connected galaxies spanning a structure formed early [2].", "A chain of twenty connected galaxies spanning a structure formed early [2]."),
    ("The detection of a chain of galaxies was reported in 2023 [2].", "The detection of a chain of galaxies was reported in 2023 [2]."),
])  # fmt: skip
def test_more_that_says_nothing(said, want):
    assert rp._lean(said) == want


@pytest.mark.parametrize(("title", "want"), [
    ("James Webb Space Telescope: Unveiling the Early Universe, Exoplanets, and Stellar Phenomena", "James Webb Space Telescope: The Early Universe, Exoplanets, and Stellar Phenomena"),
    ("Caffeine and Sleep: Exploring Dose and Timing", "Caffeine and Sleep: Dose and Timing"), ("Caffeine and Sleep: Dose, Timing, and Sensitivity", "Caffeine and Sleep: Dose, Timing, and Sensitivity"),
    ("Mapping the Ocean Floor", "Mapping the Ocean Floor"),
])  # fmt: skip
def test_a_paper_has_no_advertisement_for_a_title(title, want):
    assert rp._sober(title) == want


def test_a_part_does_not_begin_in_the_middle():
    assert rp._begun("In the same observing program, the survey found a galaxy [3]. It is old [3].") == "The survey found a galaxy [3]. It is old [3]."
    assert rp._begun("In 1914 the canal opened [2].") == "In 1914 the canal opened [2]."


def test_a_name_keeps_its_capitals():
    texts = ["The James Webb Space Telescope (JWST) was launched in 2021. The James Webb Space Telescope sees infrared light.", "Air-Source Heat Pumps (ASHPs) are common. Many homes use air-source heat pumps."]
    pages = [SimpleNamespace(passages=[t]) for t in texts]
    webb = rp._Spelled(pages, "the webb telescope", ["JWST JWST"])
    assert webb("JWST\u2019s first image was sharp. In 2022 JWST found a galaxy.") == "JWST\u2019s first image was sharp. In 2022 the James Webb Space Telescope (JWST) found a galaxy."
    assert rp._Spelled(pages, "", ["ASHPs"])("Some ASHPs are quiet.") == "Some air-source heat pumps are quiet."


def test_what_the_reader_has_to_know_of_the_pages():
    assert rp._reliance(["July 25, 2022", "", "2025", ""], [1] * 9 + [2]) == ["The dated pages are from 2022 to 2025; 2 carry no date.", "Of its 10 statements with a source, 9 stand on a single page and could not be checked against another."]
    assert rp._reliance(["", ""], [2] * 12) == ["None of them carries a date."]


def test_two_billion_is_a_number():
    assert "2" in rp._numbers("less than two billion years") and "2" not in rp._numbers("the two ships")


# ------------------------------------------------------------------ what the pages leave out (27 December: jazz ended in 1927)
class Asked:
    def __init__(self, said):
        self.said, self.prompts = said, []

    async def stream(self, messages, **_):
        self.prompts.append(messages[0].content)
        yield self.said


@pytest.mark.parametrize(
    "said, words",
    [
        ("SEARCH: Jazz history Chicago swing era 1930s\u20111940s", "Jazz history Chicago swing era 1930s-1940s"),
        ("**SEARCH:** \u201cPanama Canal expansion 2016\u201d", "Panama Canal expansion 2016"),
        ("NOTHING", ""),
        ("", ""),
        ("I would search for swing.", ""),
        ("SEARCH: swing", ""),
        ("SEARCH: " + "a very long wish " * 20, ""),
    ],
)
def test_what_to_search_for_once_more(said, words):
    model = Asked(said)
    work = rp.PaperWork("the history of jazz", kind="report", read=pages(3), solver=model)
    assert asyncio.run(rp.missing(work, TODAY, lambda: False)) == words
    assert "a report about the history of jazz" in model.prompts[0] and "[3] " in model.prompts[0]


def test_a_missing_part_gets_a_search_of_its_own(quick):
    screen = Screen([f"s{i}.example" for i in range(20)])
    screen.found = screen.found[:12]
    screen.paper.solver = model = Asked("SEARCH: moss lamp repair and safety")
    lines = screen.go()
    searches = [x for x in lines if "google" in x]
    assert searches[-1] == 'open "https://www.google.com/search?q=moss+lamp+repair+and+safety"' and len(model.prompts) == 1
    assert len(screen.paper.read) == 8 + rp.MORE and len({r[0] for r in screen.paper.read}) == 8 + rp.MORE
    assert lines[-1] == 'done "Read 11 pages for the paper"'


def test_nothing_missing_no_search(quick):
    screen = Screen([f"s{i}.example" for i in range(20)])
    screen.paper.solver = Asked("NOTHING")
    lines = screen.go()
    assert lines[-1] == 'done "Read 8 pages for the paper"' and sum("google" in x for x in lines) == 2
