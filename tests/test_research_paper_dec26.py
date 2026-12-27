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

from qwenfall.brain import research_paper as rp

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
            out, page = [], 0
            for line in prompt.split("Passages from the pages")[1].splitlines():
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
    assert said[0] == "Planning the paper" and said[1] == "Writing the introduction, 1 of 8" and any(x.endswith(", 3 of 8") or x == "Writing section 3 of 8" for x in said) and said[-1] == "Writing the abstract"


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
    assert re.fullmatch(r"\[1\] \u201cMoss lamps, part \d\.\u201d site\d\.example\. \w+ 5, 2026\. https://site\d\.example/lamp \(read December 26, 2026\)", made.entry(made.references[0]))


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
    assert styles == ["Title", "Heading1", "Normal", "Heading1", "Normal", "Heading1", "Reference"]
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
    monkeypatch.setattr(rp, "installed", lambda: {"microsoft word": "/x", "word": "/x", "notes": "/y"})
    return ran, answers


def test_where_it_goes(mac, tmp_path):
    ran, answers = mac
    assert "open in Microsoft Word" in rp.place("Word", SMALL, tmp_path) and ran[-1][:3] == ["/usr/bin/open", "-b", "com.microsoft.Word"]
    said = rp.place("", SMALL, tmp_path)
    assert "in a new note" in said and "make new note" in ran[-1][2] and ran[-1][3].startswith("<h1>Lamps &amp; &lt;Moss&gt;: A/B</h1>")
    assert "Pages is not on this Mac" in rp.place("Pages", SMALL, tmp_path)
    answers.append(1)  # macOS says no to Notes
    said = rp.place("Notes", SMALL, tmp_path)
    assert "in Documents" in said and "Automation" in said and len(list(tmp_path.glob("*.docx"))) == 2


def test_the_same_by_the_keyboard(mac):
    lines = rp.lines_for("Word", SMALL)
    assert lines[:2] == ['open "Microsoft Word"', "press cmd+n"] and lines[2].startswith('type "Lamps') and lines[-1].startswith("done ")
    assert rp.lines_for("", SMALL)[0] == 'open "Notes"'


# ------------------------------------------------------------------ on the screen
class Screen(rp.PaperSteps):
    def __init__(self, found, empty=(), stop=False):
        self.found, self.empty, self.stop = found, set(empty), stop
        self.cfg, self.clock, self._started = SimpleNamespace(guide=False, dry_run=False, max_seconds=rp.PAPER_S), SimpleNamespace(now=lambda: 0), 0
        self.ring, self.whole_page, self.provider, self._sources = SimpleNamespace(newest=lambda: None), None, None, None
        self.labels, self.unfolded = [], False
        self.paper = rp.PaperWork(SUBJECT, "Word", self.labels.append)

    async def page_text(self):
        return ["Published May 3, 2026", "Text"], []

    async def _ai_overview(self):
        if not self.unfolded:
            self.unfolded = True
            return 'click 5 5 "Show more"', ""
        return "", "The lamp is green."

    async def _page_sentences(self):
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
    monkeypatch.setattr(rp, "asyncio", SimpleNamespace(sleep=nothing))


def test_the_pages_are_opened_and_read(quick):
    screen = Screen([f"s{i}.example" for i in range(20)], empty=["s1.example"])
    lines = screen.go()
    assert lines[:3] == ['open "https://www.google.com/search?q=the+Velora+moss+lamp"', 'click 5 5 "Show more"', 'open "https://s0.example/lamp"']
    assert lines[-1] == 'done "Read 8 pages for the paper"' and sum("google" in x for x in lines) == 2  # the first search had five
    assert len({r[0] for r in screen.paper.read}) == 8 and screen.paper.read[0][3] == "May 3, 2026" and screen.paper.overview
    assert screen.labels[0] == "Reading 1 of 8" and screen.labels[-1] == "Reading 8 of 8"
    assert screen.go() == []


def test_a_stop_and_no_pages(quick):
    assert Screen([], stop=True).go() == []
    assert Screen([]).go()[-1].startswith('say "I found too few pages')


def test_from_the_pages_to_the_note(mac):
    work = rp.PaperWork(SUBJECT, "", read=pages())
    said = asyncio.run(rp.finish(work, Model(), TODAY, lambda: False))
    assert re.fullmatch(r"The research paper is in a new note \([\d,]+ words, 8 sources\)\.", said), said
