"""The owner, 27 December: a summary, a report and a research paper are three things and look like it; an outline and a review are
two more. All of them from real pages, and nothing in them that no page says. The lamp and its model are those of the paper's tests."""

import asyncio
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace
from xml.dom import minidom

import pytest

import test_paper_wiring_dec26 as wiring
import test_research_paper_dec26 as papers
from tantis import documents as d
from tantis.brain import reports as rr, research_paper as rp

LIES = ["The Velora lamp was invented in 1874 by the brothers Quillfeather [1].", "Prices rose sharply after the war because copper was rare [3]."]


class Model(papers.Model):
    """Answers in the lines that it is asked for, with passages of the prompt and lies between them."""

    def __init__(self, **more):
        super().__init__(LIES, **more)

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        prompt = messages[-1].content
        own = {"You write a summary": self.summary, "You make an outline": self.outline_of, "You write a review": self.review, "You plan a report": self.plan, "A report about": self.table, "This is a report": self.findings}
        # A second try stands in the conversation of the first, and a table in that of the sections: their passages are all before it.
        first, seen = messages[0].content, "\n\n".join(m.content for m in reversed(messages) if m.role == "user") + "\n\n"
        for start, answer in own.items():
            if (prompt.startswith(start) or len(messages) > 1 and first.startswith(start)) and not self.silent:
                self.asked.append(prompt)
                yield answer([(m[1], m[2]) for m in re.finditer(r"(?s)\[(\d+)\] [^\n]*:\n- (.*?)(?=\n\[\d+\]|\n\n)", seen)], prompt)
                return
        async for x in super().stream(messages, max_tokens=max_tokens):
            yield x

    def facts(self, pages):
        out = [f"{s[:-1]} [{n}]." for n, text in pages for s in rp.sentences(text.replace("\n- ", " "))[:6]]
        return out[::3] + out[1::3]

    def summary(self, pages, _):
        f = self.facts(pages)
        number = [(m[1], f"units that the {w[0]} {w[1]} beside", s[-3:-2]) for s in f if (m := re.search(r"at (\d+) units", s)) and (w := re.search(r"The (\w+) of the lamp (\w+)", s).groups())]
        return "\n".join(["TITLE: The Moss Lamp", f"ANSWER: {f[0]} {LIES[0]} {f[1]}", *(f"FIGURE: {a} | {b} [{c}]" for a, b, c in number[:2]), "FIGURE: 88,000 | lamps sold in 1912 [1]", *(f"POINT: Side {i} | {x}" for i, x in enumerate(f[2:7])), f"POINT: Its origin | {LIES[1]}"])

    def outline_of(self, pages, _):
        f = [x.replace("].", "]") for x in self.facts(pages)]
        out = ["TITLE: The Moss Lamp"]
        for i in range(5):
            out += [f"{i + 1}. Main part {'one two three four five'.split()[i]}", f"- {f[3 * i]}", f"-- {f[3 * i + 1]}", f"- {f[3 * i + 2]}"]
        return "\n".join([*out, "6. A part of lies", "- Invented in 1874 by the brothers Quillfeather [1]", "-- Copper was rare after the war in 1874 [1]"])

    def review(self, pages, _):
        f = self.facts(pages)
        return "\n".join(["TITLE: The Moss Lamp", f"VERDICT: {f[0]} {f[1]}", *(f"GOOD: {x}" for x in f[2:5]), f"GOOD: {LIES[0]}", *(f"BAD: {x}" for x in f[5:8]), *(f"PART: Side {i} | {f[8 + i]} {f[11 + i]}" for i in range(3)), f"SUITS: {f[15]}"])

    def plan(self, *_):
        return "TITLE: The Moss Lamp in Use\n1. Housing and Lens | housing, lens, hinge\n2. Light and Moisture | moisture, daylight\n3. Where It Stands | greenhouses, libraries\n4. Who Uses It | inspectors, gardeners\n5. Sold 88,000 times | sales"

    def table(self, pages, _):
        rows = [re.search(r"The (\w+) of the lamp (\w+) (\w+) .*? at (\d+) units.*\[(\d+)\]", s).groups() for s in self.facts(pages)]
        return "TITLE: What was measured\nHEAD: Part | What it does | Units\n" + "\n".join(f"ROW: {a} | {b} {c} | {n} units [{p}]" for a, b, c, n, p in rows[:4]) + "\nROW: handle | was sold in 1912 | 88,000 [1]\nROW: too | few"

    def findings(self, _, prompt):
        said = [re.sub(r"\s*\[\d+\]", "", s) for s in re.findall(r"The \w+ of the lamp[^.]+\.", prompt)]
        return "\n".join(f"- {s}" for s in [LIES[0][:-5] + ".", *said[:4]])


def made(kind, model=None, sources=None, **more):
    said = []
    got = asyncio.run(rr.write_report(model or Model(), kind, papers.SUBJECT, more.pop("overview", ""), sources or papers.pages(), papers.TODAY, more.pop("stopping", lambda: False), said.append))
    return got, said


def everything(r):
    table = [r.table[0], *r.table[1], *(c for row in r.table[2] for c in row)] if r.table else []
    return " ".join([r.title, r.answer, *r.findings, *r.good, *r.bad, *(x for _, x in r.levels), *(f"{a} {b}" for a, b in [*r.figures, *r.points]), *(f"{s.heading} {' '.join(s.paragraphs)}" for s in r.sections), *table])


KINDS = ["summary", "report", "outline", "review"]


@pytest.mark.parametrize("kind", KINDS)
def test_nothing_that_no_page_says(kind):
    got, said = made(kind, overview="The Velora lamp costs $31,337.")
    text = everything(got)
    assert not re.search(r"1874|Quillfeather|copper|88,000|1912|31,337|cookies", text, re.I) and got.words >= rr.LEAST_WORDS[kind]
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
    assert cited == {r.n for r in got.references} == set(range(1, len(got.references) + 1))  # numbered as they come
    assert said[0].endswith(kind) and got.read_on == "December 26, 2026"


def test_the_parts_of_each():
    s, _ = made("summary")
    assert s.answer and len(s.points) >= 4 and s.points[0][0] == "Side 0."
    r, said = made("report")
    assert [x.heading for x in r.sections] == ["Housing and Lens", "Light and Moisture", "Where It Stands", "Who Uses It"] and len(r.findings) == 4
    assert r.table[1] == ["Part", "What it does", "Units"] and 3 <= len(r.table[2]) <= 4 and all(re.search(r"\[\d+\]$", row[-1]) for row in r.table[2])
    assert said == ["Planning the report", *(x for x in said[1:-3]), "Making the table", "Writing the key findings", "Reading it through once more"]
    o, _ = made("outline")
    assert [n for n, _ in o.levels][:5] == [0, 1, 1, 1, 0] and not any("lies" in x or x.endswith(".") for _, x in o.levels)
    v, _ = made("review")
    assert v.answer and len(v.good) == 3 == len(v.bad) and v.sections[-1].heading == "Who it suits"


# ------------------------------------------------------------------ the documents
@pytest.mark.parametrize("kind", [*KINDS, "research paper"])
def test_each_has_its_own_form(kind, tmp_path):
    got = papers.written(Model())[0] if kind == "research paper" else made(kind)[0]
    path = rp._new_file(got, tmp_path)
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n).decode() for n in z.namelist()}
    for n, x in parts.items():
        minidom.parseString(x)
        assert n.endswith((".xml", ".rels"))
    text, styles = parts["word/document.xml"], parts["word/styles.xml"]
    assert styles == got.form.styles and set(re.findall(r'<w:(?:pStyle|rStyle) w:val="(\w+)"', text)) <= set(re.findall(r'w:styleId="(\w+)"', styles))
    assert set(re.findall(r'r:id="(\w+)"', text)) <= set(re.findall(r'Id="(\w+)"', parts["word/_rels/document.xml.rels"]))
    assert "</w:tbl><w:tbl>" not in text and "</w:tbl><w:sectPr" not in text
    if kind == "research paper":
        assert "Times New Roman" in styles and "tbl>" not in text and "1. Introduction" in text and "header1.xml" in str(parts.keys()) and set(re.findall(r'<w:color w:val="(\w+)"', styles)) == {"000000", "0563C1"}
    else:
        plain = re.sub(r"<[^>]+>", "", text)
        assert not re.search(r"\[\d+\]", plain) and "Sources" in plain  # small numbers instead, that lead to their source
        assert set(re.findall(r'w:anchor="(\w+)"', text)) <= set(re.findall(r'w:name="(source\d+)"', text))


def test_the_five_do_not_look_alike():
    assert len({f.template for f in d.FORMS}) == len({f.styles for f in d.FORMS}) == 5


@pytest.mark.parametrize("form", d.FORMS, ids=lambda f: f.template)
def test_the_owners_own_look_is_used(form, tmp_path):
    changed = form.styles.replace('w:sz w:val="22"', 'w:sz w:val="23"')
    d.write(d.sample(form=form), tmp_path / form.template, changed, form)
    assert d.styles_of(tmp_path, form) == changed != form.styles and all(d.styles_of(tmp_path, f) == f.styles for f in d.FORMS if f is not form)


@pytest.mark.parametrize("kind", KINDS)
def test_as_a_note(kind):
    got, _ = made(kind)
    note = got.html()
    assert note.startswith(f"<h1>{got.title}</h1>") and "https://site" in note and note.count("<ul>") == note.count("</ul>")
    minidom.parseString("<x>" + note.replace("<br>", "<br/>") + "</x>")


def test_where_it_goes(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(rp, "subprocess", SimpleNamespace(run=lambda a, **_: ran.append(a) or SimpleNamespace(returncode=0), TimeoutExpired=TimeoutError))
    monkeypatch.setattr(rp, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr("tantis.brain.destination.installed", lambda: {"microsoft word": "/x", "word": "/x", "notes": "/y"})
    got, _ = made("summary")
    assert rp.place("Word", got, tmp_path).startswith("The summary is open in Microsoft Word") and Path(ran[-1][-1]).exists()
    assert rp.place("Notes", got, tmp_path).startswith("The summary is in a new note")


# ------------------------------------------------------------------ when it does not work
def test_stopped_silent_or_thin():
    assert made("report", stopping=lambda: True)[0] is None
    with pytest.raises(rp.PaperError, match="did not answer"):
        made("summary", Model(silent=True))
    with pytest.raises(rp.PaperError, match="too few pages"):
        made("review", sources=papers.pages(1))
    with pytest.raises(rp.PaperError, match="The summary is written by gpt-oss"):
        asyncio.run(rr.write_report(None, "summary", "x", "", papers.pages(), papers.TODAY, lambda: False))


class Thin(Model):
    """Most of what it writes does not hold: from pages that say little. `right`: so many facts in each of the first `turns` tries."""

    def __init__(self, right, turns=3):
        super().__init__()
        self.right, self.turns, self.tries = right, turns, []  # a list: the writer asks a copy of the model

    def summary(self, pages, _):
        self.tries.append(1)
        turn, f = len(self.tries), self.facts(pages)
        mine = f[(turn - 1) * self.right : turn * self.right] if turn <= self.turns else []
        return "\n".join(["TITLE: The Moss Lamp", f"ANSWER: {LIES[0]}", *(f"POINT: Side {turn}{i} | {x}" for i, x in enumerate(mine)), f"POINT: Its origin | {LIES[1]}"])


def test_a_thin_summary_gets_a_third_try_and_a_short_one_is_not_lost():
    """28 December: eight pages were read, and there was no document at all."""
    model = Thin(1, turns=2)
    got, _ = made("summary", model)
    assert len(model.tries) == 3 and rr.SHORT_WORDS <= got.words < rr.LEAST_WORDS["summary"] and "Quillfeather" not in str(got)
    model = Thin(3)  # half a page in two tries: the third adds to it
    got, _ = made("summary", model)
    assert len(model.tries) == 3 and got.words >= 1.8 * rr.LEAST_WORDS["summary"]
    with pytest.raises(rp.PaperError, match="did not give enough for a summary"):
        made("summary", Thin(0))


# ------------------------------------------------------------------ fuller, 28 December: "Sony cameras" had one point
GLUED = [("a.example", "Cameras", "https://a.example/x", None, ["The A7 V has a full-frame sensor with 33MP and shoots 30fps without a blackout in the finder. " + "The body is made of metal and holds two cards for all who work with it. " * 8])]


@pytest.mark.parametrize(("said", "stays"), [
    ("The A7 V has a full-frame sensor with 33 MP and shoots 30 fps [1].", True),
    ("The A7 V has a full-frame sensor with 61 MP and shoots 30 fps [1].", False),
    ("The A7 V has a full-frame sensor from ACME with 33 MP [1].", False),
])  # fmt: skip
def test_a_unit_that_is_glued_to_its_number(said, stays):
    assert bool(rp._Judge(rp._pages(GLUED), "Sony cameras").judge(said)) is stays


@pytest.mark.parametrize(("new", "other"), [
    ("High-resolution models are the 50-MP Alpha 1 and the 61-MP Alpha 7R VI.", True),
    ("The A7R VI delivers 67 MP.", False),  # rounded
    ("The A7R V delivers 61 MP.", False),  # another model
    ("The A7R VI shoots 30 fps.", False),  # another unit
    ("The battery of the A7R VI holds, and 61 MP are what the older one had.", False),  # not said of it
])  # fmt: skip
def test_one_model_has_one_number(new, other):
    assert rp._other_amount(new, ["The line includes the 33-MP A7 V, the 66.8-MP A7R VI and the ZV-E10."]) is other


def test_the_same_number_of_the_same_model_is_told_once():
    before = ["The flagship A1 II provides a 60.1-megapixel stacked sensor, a 30 fps burst and 8K video."]
    assert rp._amount_told("Sony Alpha 1 II delivers 60.1 MP from a stacked sensor, a 30 fps burst and 8K video.", before)
    assert not rp._amount_told("Sony Alpha 1 II delivers 60.1 MP and was made in Thailand by hand from titanium and glass.", before)


def test_no_hole_where_a_sentence_was_taken_out():
    w = rr._Reporter("report", Model(), papers.SUBJECT, "", rp._pages(papers.pages()), papers.TODAY, lambda: False, None)
    facts = [f"{s[:-1]} [1]." for s in w.pages[0].passages[0:4]]
    one, two = (rp.sentences(x)[0] for x in (facts[0], facts[2]))
    one, two = (x if x.endswith("].") else x[:-1] + " [1]." for x in (one, two))
    after = "This " + two[4:]
    got = asyncio.run(w.checked(f"{one} {LIES[0]} {after}", "", 200))
    assert len(got) == 1 and "This" not in got[0]


@pytest.mark.parametrize(("title", "host", "want"), [
    ("8 Reasons Why Rome Fell | HISTORY", "history.com", "8 Reasons Why Rome Fell"), ("Science Overview - NASA Science", "science.nasa.gov", "Science Overview"),
    ("Jazz Origins in New Orleans - New Orleans Jazz (U.S. National Park Service)", "nps.gov", "Jazz Origins in New Orleans"),
    ("The 10 greatest JWST discoveries, so far | Astronomy.com", "astronomy.com", "The 10 greatest JWST discoveries, so far"), ("", "a.example", "a.example"), ("Heat pumps \u2013 a guide", "energy.gov", "Heat pumps \u2013 a guide"),
])  # fmt: skip
def test_the_title_of_a_page(title, host, want):
    assert rp._title(title, host) == want


@pytest.mark.parametrize(("said", "kind", "subject", "into"), [
    ("Write a report on black holes in Word", "report", "black holes", "Word"), ("Make me a summary of the history of jazz in Word", "summary", "the history of jazz", "Word"),
    ("Create an outline on the causes of World War I", "outline", "the causes of World War I", ""), ("Write a review of the Sony FX3 in Word", "review", "the Sony FX3", "Word"),
    ("Write a white paper on wind energy", "report", "wind energy", ""), ("Generate a research paper on black holes in Word", "research paper", "black holes", "Word"),
    ("Write an overview of the Roman Empire in a Word document", "summary", "the Roman Empire", "Word"), ("Write a journal article on sleep in Word", "research paper", "sleep", "Word"),
])  # fmt: skip
def test_from_the_words_to_the_kind(monkeypatch, said, kind, subject, into):
    got, _, b = wiring.check(monkeypatch, said)
    assert got and (b.paper.kind, b.paper.subject, b.paper.app) == (kind, subject, into) and b.cfg.max_seconds == rp.PAPER_S
    with pytest.raises(rp.PaperError, match=f"Private.*no {kind}"):
        wiring.check(monkeypatch, said, target="Safari")


@pytest.mark.parametrize("said", ["Open my report", "Summarize this page", "Give me a summary of black holes", "Send the report to Sam", "Write a report on this", "Make a summary of this video in Word"])
def test_what_is_no_such_request(monkeypatch, said):
    assert not wiring.check(monkeypatch, said)[0]


@pytest.mark.parametrize("kind", KINDS)
def test_it_is_finished_as_what_it_is(kind, monkeypatch):
    put, said = [], []
    monkeypatch.setattr(rp, "place", lambda app, got: put.append((app, got)) or "ok")
    work = rp.PaperWork(papers.SUBJECT, "Word", kind=kind, read=papers.pages())
    assert asyncio.run(rp.finish(work, Model(), papers.TODAY, lambda: False, said.append)) == "ok"
    assert put[0][0] == "Word" and put[0][1].kind == kind and work.want == (5 if kind in ("summary", "outline") else 8) and all(len(x) <= 60 for x in said)


def test_mice_are_no_people():
    texts = ["Menu", *(f"Two weeks of caffeine changed the daily sleep of the group {w} and raised deep sleep by {n} minutes in the light period." for w, n in zip("one two three four five six".split(), range(11, 17), strict=True))]
    judge = rp._Judge(rp._pages([("a.example", "Caffeine and sleep in mice", "https://a.example/1", None, texts), ("b.example", "Lamps", "https://b.example/1", None, papers.pages(1)[0][4])]), "caffeine and sleep")
    assert not judge.judge("Two weeks of caffeine raised deep sleep by 11 minutes in the light period [1].")
    assert judge.judge("In mice, two weeks of caffeine raised deep sleep by 11 minutes in the light period [1].")


def test_facts_of_two_pages_have_both_numbers():
    fill = papers.pages(2)
    one = [*fill[0][4], "The Orlo telescope was launched from French Guiana on December 25, 2021, with an Ariane rocket."]
    two = [*fill[1][4], "The Orlo telescope sits 1.5 million kilometers from Earth and looks at infrared light all day."]
    judge = rp._Judge(rp._pages([("a.example", "Orlo is launched", "https://a.example/1", None, one), ("b.example", "Where Orlo is", "https://b.example/1", None, two)]), "the Orlo telescope")
    assert judge.judge("The Orlo telescope was launched on December 25, 2021, and sits 1.5 million kilometers from Earth.").endswith(" [1][2].")
    assert not judge.judge("The Orlo telescope was launched on December 25, 2024, and sits 1.5 million kilometers from Earth.")


@pytest.mark.parametrize(("said", "want"), [
    ("Efficiency fell by 5.6 % (p =.008), underscoring the need for personal guidelines [3].", "Efficiency fell by 5.6 % (p =.008) [3]."),
    ("These findings underscore the importance of dose [1].", ""), ("Understanding these nuances allows photographers to select lenses [1].", ""),
    ("This study examines how aperture works [4].", "This paper examines how aperture works."), ("How do dose and timing matter [3]?", "How do dose and timing matter?"),
    ("The canal opened in 1914, reducing the trip by 8,000 miles [2].", "The canal opened in 1914, reducing the trip by 8,000 miles [2]."), ("These 14 trials highlight the role of dose [2].", "These 14 trials highlight the role of dose [2]."),
])  # fmt: skip
def test_what_says_nothing_goes(said, want):
    assert rp._lean(said) == want


def test_large_figures_stand_beside_their_words():
    page = [*papers.pages(1)[0][4], "The main mirror of the lamp has a diameter of 6.5 meters and was polished for nine years by hand."]
    w = rr._Reporter("summary", None, papers.SUBJECT, "", rp._pages([("a.example", "One", "https://a.example/1", None, page), *papers.pages(2)]), papers.TODAY, lambda: False, None)
    assert w._figures(["6.5 m | Diameter of the main mirror [2]", "9 years | polishing the mirror by hand [1]", "88 m | height of the mirror [1]", "6.5 m | price of the ticket [1]"]) == [("6.5 m", "diameter of the main mirror[1]"), ("9 years", "polishing the mirror by hand[1]")]


# ------------------------------------------------------------------ the second reading
CANAL = [*papers.pages(1)[0][4], "The Orlo canal treaty was signed by both presidents in 1977 after long talks.", "The Senate ratified the Orlo canal treaty in 1978 by two votes.", "In 2016 the Orlo authority invested $6 billion to double the capacity of the canal.", "The Orlo canal earns 4 percent of the country's economic output each year."]


def reader(answer):
    class Second(Model):
        async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
            prompt = messages[-1].content
            self.asked.append(prompt)
            yield answer if prompt.startswith("Each statement") else "none"

    pages = rp._pages([("a.example", "The Orlo canal", "https://a.example/1", None, CANAL)])
    return rr._Reporter("summary", Second(), "the Orlo canal", "", pages, papers.TODAY, lambda: False, None)


WRONG = ["The Orlo canal treaty was signed in 1978 by both presidents [1].", "The Orlo authority invested $6 billion in 2016 to double the capacity of the canal [1].", "In 2016 the Orlo authority doubled the capacity, which made 4 percent of the country's output [1]."]


def test_put_together_wrongly():
    w = reader("1. The Orlo canal treaty was signed in 1977 and ratified by the Senate in 1978. [1]\n2. OK\n3. none")
    ok = asyncio.run(w.sure([[x] for x in WRONG], ""))
    assert ok[0, 0] == "The Orlo canal treaty was signed in 1977 and ratified by the Senate in 1978 [1]." and ok[1, 0] == WRONG[1] and ok[2, 0] == "" and w.corrected == 2
    asked = next(p for p in w.solver.asked if p.startswith("Each statement"))
    assert "signed by both presidents in 1977" in asked and "ratified" in asked  # the source's own sentences stand beside it


@pytest.mark.parametrize("answer", ["", "All of them are fine.", "1. OK\n2. OK\n3. OK", "9. none", "1 ok"])
def test_an_answer_that_says_nothing_changes_nothing(answer):
    assert list(asyncio.run(reader(answer).sure([[x] for x in WRONG], "")).values()) == WRONG


def test_a_correction_is_checked_too():
    ok = asyncio.run(reader("1. The Orlo canal treaty was signed in 1969 by President Quill. [1]").sure([[WRONG[0]]], ""))
    assert ok[0, 0] == ""


def test_the_plan_sees_all_of_each_page():
    model = Model()
    made("report", model)
    plan = next(p for p in model.asked if p.startswith("You plan a report"))
    assert plan.count("\n- ") >= 8 * 5 and len(plan) < 12_000


def test_a_table_with_a_column_for_the_source():
    class Sourced(Model):
        def table(self, pages, prompt):
            return re.sub(r" \[(\d+)\]$", r" | [\1]", super().table(pages, prompt), flags=re.M).replace("| Units", "| Units | Source")

    got, _ = made("report", Sourced())
    assert got.table[1] == ["Part", "What it does", "Units"] and len(got.table[2]) >= 3


def test_no_point_stands_alone_under_another():
    lines = [(0, "Dose"), (1, "400 mg disrupts sleep[1]"), (2, "Costs 50 minutes of it[1][2]"), (1, "100 mg does not[1]"), (0, "Timing"), (1, "Late cups count[2]"), (2, "At 3 hours[2]"), (2, "At 6 hours[2]"), (1, " ".join(["long"] * 30)), (2, "Buddy Bolden played")]
    assert rr._in_pairs(lines) == [(0, "Dose"), (1, "400 mg disrupts sleep: Costs 50 minutes of it[1][2]"), (1, "100 mg does not[1]"), (0, "Timing"), (1, "Late cups count[2]"), (2, "At 3 hours[2]"), (2, "At 6 hours[2]"), (1, " ".join(["long"] * 30)), (1, "Buddy Bolden played")]


def test_a_correction_without_a_number_keeps_the_old_one():
    ok = asyncio.run(reader("1. The Orlo canal treaty was signed in 1977 by both presidents. (1978 was the vote)").sure([[WRONG[0]]], ""))
    assert ok[0, 0] == "The Orlo canal treaty was signed in 1977 by both presidents [1]."


@pytest.mark.parametrize("said", [
    "Ragtime and marches shaped jazz, but the sources do not state that they were combined [1].", "The passages say that the canal opened in 1914 [1].", "The date is not mentioned in the text [2].",
])  # fmt: skip
def test_no_word_about_the_sources(said):
    assert rp._lean(said) == ""


@pytest.mark.parametrize("said", ["The main sources of light were gas lamps [1].", "The city's sources of water dried up in 1910 [1].", "Texts from 1850 mention the lamp [1]."])
def test_sources_of_something_else_stay(said):
    assert rp._lean(said) == said


def test_what_is_from_memory_is_not_asked_again():
    model = Model()
    w = rr._Reporter("report", model, papers.SUBJECT, "", rp._pages(papers.pages()), papers.TODAY, lambda: False, None)
    asyncio.run(w.checked(f"{LIES[0]} In 1911 it was shown by Orville Penhaligon in Lisbon [2].", "", 200))
    assert not any(p.startswith("These sentences") for p in model.asked) and w.dropped == 2


def test_a_table_of_years():
    text = [*papers.pages(1)[0][4], "The town of Orlo was founded in 1718 by sailors and grew fast in the years after that.", "The town returned to the French in 1803 after a long war over the river.", "The Orlo club played there from 1912 to 1913 with a band of six people."]
    w = rr._Reporter("report", None, "Orlo", "", rp._pages([("a.example", "Orlo", "https://a.example/1", None, text)]), papers.TODAY, lambda: False, None)
    assert [w._row_of(x, [1]) for x in (["Town founded", "1718"], ["French return", "1803"], ["Orlo club", "1912-13"], ["Town founded", "1803"], ["Bank opened", "1718"])] == [1, 1, 1, 0, 0]


@pytest.mark.parametrize(("figure", "against"), [
    (("$350 million", "cost of construction [1]"), True), (("$375 million", "cost of construction [1]"), False), (("50 miles", "length of the canal [1]"), False),
    (("13,000 vessels", "annual traffic [3]"), False), (("48 miles", "length of the waterway [2]"), True), (("1914", "year of the opening [1]"), False),
])  # fmt: skip
def test_the_figures_agree_with_the_text(figure, against):
    said = ["The canal is a waterway with a length of 50 miles [1].", "It opened in 1914, had a cost of $375 million, and was handed over in 1999 [1]."]
    assert rr._against(figure, said) == against


@pytest.mark.parametrize(("new", "old", "told"), [
    ("The canal shortens the shipping route between the oceans for merchant ships [4].", "The canal shortens the shipping route between the oceans, opened trade for merchant ships and remains vital [3].", True),
    ("The canal shortens the shipping route between the oceans by 8,000 miles [4].", "The canal shortens the shipping route between the oceans for merchant ships [3].", False),
    ("The first trial gave 40 women caffeine before their training in the morning [1].", "The first trial gave 12 women caffeine before their training in the morning [1].", False),
])  # fmt: skip
def test_what_was_said_already(new, old, told):
    assert rp._told(rp._CITE.sub("", new), rp._CITE.sub("", old)) == told


def test_one_way_to_write_a_date():
    assert rp._plain("It opened on 15 August 1914, and August 15 1914 was a Saturday.") == "It opened on August 15, 1914, and August 15, 1914 was a Saturday."


@pytest.mark.parametrize("said", ["The section profiles pioneering musicians who shaped early jazz [1].", "Miles Davis and Billie Holiday are mentioned as celebrated musicians [3]."])
def test_no_word_about_the_report_itself(said):
    assert not rp._lean(said)


def test_a_century_is_its_hundreds():
    assert rp._numbers("in the late nineteenth century") & rp._numbers("in the late 1800s")


def test_a_sentence_is_written_again_from_what_is_near_it():
    """Not from all passages once more: that took two and a half minutes (27 December)."""
    w = rr._Reporter("summary", Model(), papers.SUBJECT, "", rp._pages(papers.pages()), papers.TODAY, lambda: False, None)
    page = w.pages[2]
    said = next(x for x, *_ in page.sentences if len(x.split()) > 8)
    near = w.nearest([said])
    assert said[:420] in near and f"[{page.n}] " in near and len(near) < 0.4 * len(w.evidence(papers.SUBJECT, 13_000))


# ------------------------------------------------------------------ round 4: heat pumps and jazz
def test_short_forms_are_written_out_where_they_come_first():
    page = rp._pages([("a.org", "Heat", "https://a.org/x", None, ["An air-source heat pump (ASHP) is judged by its coefficient of performance (COP). The ground heat exchanger (GHE) is a pipe. " + "Warm air rises in the house and cools down at the window again. " * 12])])
    now = rp._Spelled(page, "heat pumps", ["ASHPs work.", "Cold ASHPs need backup and the COP falls at NASA."])
    assert now("ASHPs work [1]. The COP falls.") == "Air-source heat pumps (ASHPs) work [1]. The coefficient of performance falls."
    assert now("Cold ASHPs need backup, says NASA.") == "Cold ASHPs need backup, says NASA."


class NoVerdict(Model):
    def review(self, pages, prompt):
        return re.sub(r"VERDICT: .*", "VERDICT: It was praised by the brothers Quillfeather in 1874.", super().review(pages, prompt))

    async def stream(self, messages, **more):
        if messages[-1].content.startswith("This is a review of"):
            self.asked.append("verdict")
            yield re.search(r"For it: (.*)", messages[-1].content)[1]
            return
        async for x in super().stream(messages, **more):
            yield x


def test_a_review_has_a_verdict_and_never_an_empty_box(tmp_path):
    model = NoVerdict()
    got, _ = made("review", model)
    assert model.asked.count("verdict") == 1 and len(got.answer.split()) > 5 and "1874" not in got.answer
    got.answer = ""
    rp.write_docx(got, tmp_path / "x.docx")
    assert "Verdict" not in re.sub(r"<[^>]+>", " ", zipfile.ZipFile(tmp_path / "x.docx").read("word/document.xml").decode())


@pytest.mark.parametrize(("subject", "model", "want"), [
    ("the history of jazz", "History of Jazz Origins", "The History of Jazz"), ("the sony fx3", "Sony FX3", "Sony FX3"), ("black holes", "Black Holes", "Black Holes"),
    ("why the sky is blue", "The Sky", "Why the Sky Is Blue"),
])  # fmt: skip
def test_the_title_is_what_was_asked_for(subject, model, want):
    text = "The Sony FX3 is a camera, and Sony makes others. Jazz has a history, and the sky is blue over black holes. " * 8
    w = rr._Reporter("report", None, subject, "", rp._pages([("a.org", "A page", "https://a.org/x", None, [text])]), papers.TODAY, lambda: False, None)
    assert w._title(f"TITLE: {model}") == want


def test_one_of_the_first_is_not_the_first():
    text = "One of the first jazz records, with an orchestra led by Kid Ory, was made in Los Angeles in 1921. The largest hall of the city stood by the river. " + "Bands played on the boats and in the parks on every warm evening. " * 10
    judge = rp._Judge(rp._pages([("a.org", "Jazz", "https://a.org/x", None, [text])]), "the history of jazz")
    assert not judge.judge("Kid Ory made the first jazz record in Los Angeles in 1921 [1].")
    assert judge.judge("Kid Ory made one of the first jazz records in Los Angeles in 1921 [1].")
    assert judge.judge("The largest hall of the city stood by the river [1].") and not judge.judge("The oldest hall of the city stood by the river [1].")


def test_a_figure_has_its_unit():
    text = "The universe has an age of 13.7 billion years, as its first light tells. The hole has a mass of 4 million suns. " + "Stars form in clouds of dust and gas that fall together slowly. " * 12
    w = rr._Reporter("summary", None, "black holes", "", rp._pages([("a.org", "Holes", "https://a.org/x", None, [text])]), papers.TODAY, lambda: False, None)
    assert w._figures(["13.7 | age of the universe in billions of years [1]", "4 million | mass of the hole in suns [1]"])[0] == ("13.7 billion years", "age of the universe[1]")


# ------------------------------------------------------------------ round 5: Webb and the FX3
def test_what_was_done_is_not_still_to_come():
    text = "A team that studies the JADES survey found about 80 objects that changed in brightness over time. Next year the telescope will look at the moons of Jupiter with its spectrograph. " + "Its mirror is made of gold and beryllium and folds up for the launch. " * 10
    judge = rp._Judge(rp._pages([("a.org", "Webb", "https://a.org/x", None, [text])]), "the James Webb telescope")
    assert not judge.judge("The next decade will see the telescope find about 80 objects of the JADES survey that changed in brightness [1].")
    assert judge.judge("The telescope will look at the moons of Jupiter with its spectrograph [1].")


def test_a_section_does_not_begin_with_his():
    w = rr._Reporter("report", None, papers.SUBJECT, "", rp._pages(papers.pages()), papers.TODAY, lambda: False, None)
    good = [s for p in w.pages[:3] for s, *_ in p.sentences][:3]

    async def sure(rows, _):
        return {(i, j): s for i, row in enumerate(rows) for j, s in enumerate(row)}

    w.sure = sure
    got = asyncio.run(w.checked("His lamp stood in the hall of the house for many years [1]. " + " ".join(good), "", 200))
    assert "His lamp" not in " ".join(got) and good[0][:-1] in " ".join(got)


def test_a_thin_summary_takes_from_the_second_try():
    first = rr.Report("summary", "Aperture", "The aperture sets how much light enters the lens [1].")
    first.points = [("Lens errors.", "Wide apertures bring spherical and chromatic errors that cost sharpness at the edges [2].")]
    second = rr.Report("summary", "Aperture", "The aperture sets how much light enters the lens [1]. Most lenses are sharpest two or three stops below their maximum [2].")
    second.points = [
        ("Lens errors.", "Spherical and chromatic errors at wide apertures cost sharpness at the edges [2]."),
        ("Diffraction.", "The smaller the opening, the more the light spreads out and blurs fine detail [2]."),
    ]
    got = rr._joined(first, second)
    assert got.answer.endswith("below their maximum [2].")
    assert [lead for lead, _ in got.points] == ["Lens errors.", "Diffraction."]


def test_a_line_of_an_outline_stays_a_note():
    long = "The collapse of massive stars occurs when a star at least eight times the mass of the Sun reaches its end, forming a core of iron; the outer layers fall onto this core, leading to a supernova[3]"
    assert rr._note(long) == "The collapse of massive stars occurs when a star at least eight times the mass of the Sun reaches its end[3]"
    assert rr._note("Gravity lets nothing out[1]") == "Gravity lets nothing out[1]"


def test_no_capital_after_the_colon():
    got = rr._in_pairs([(0, "Basics"), (1, "Nothing escapes, not even light[1]"), (2, "The point of no return is the event horizon[2]")])
    assert got[1] == (1, "Nothing escapes, not even light: the point of no return is the event horizon[1][2]")


def test_small_letters_behind_a_colon():
    pages = rp._pages([("a.org", "Black holes", "https://a.org/x", None, ["Some primordial black holes are very old. The telescope Hubble saw many of them in the sky at night. " * 6])])
    w = rr._Reporter("outline", Model(), "black holes", "", pages, papers.TODAY, lambda: False, None)
    assert w._small("Shortly after the Big Bang: Primordial black holes form[1]") == "Shortly after the Big Bang: primordial black holes form[1]"
    assert w._small("Seen from space: Hubble images[1]") == "Seen from space: Hubble images[1]"


REVIEWED = [
    "4K UHD recording up to 120p with 10-bit 4:2:2 internal capture.", "Dual media slots support SD and CFexpress Type A for high-speed recording.", "No electronic viewfinder forces reliance on the rear screen for framing.",
    "The highest data rate of 1200 Mbps needs costly CFexpress cards, limiting affordability.", "Two XLR inputs and a jack provide audio options at all frame rates for videographers who record in the field.",
]  # fmt: skip


@pytest.mark.parametrize(("said", "good"), [
    ("Its powerful 4K 120p recording and media slots give it an edge, but the lack of an electronic viewfinder and the need for costly CFexpress cards temper its appeal.", True),
    ("It suits videographers who value frame rates and audio, yet it may deter those who prefer a simpler, more affordable setup.", True),
    ("Its 8K recording gives it an edge, but the lack of a viewfinder tempers its appeal.", False),  # another number
    ("It beats the Canon in recording, and the viewfinder is good.", False),  # another name
    ("Its battery, autofocus and stabilization make it the right choice for weddings and wildlife.", False),  # of nothing in the review
])  # fmt: skip
def test_a_verdict_may_judge_but_not_invent(said, good):
    page = rp._Page(1, rp.Reference(1, "Sony FX3", "", ""), REVIEWED)
    assert rr._judges(said, page) is good


def test_a_review_always_has_a_verdict():
    class Odd(Model):
        async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
            if messages[-1].content.startswith("This is a review"):
                yield "The Canon beats it with 9,999 lines. Nobody in Paris would buy it."
                return
            async for x in super().stream(messages, max_tokens=max_tokens):
                yield x

    got = made("review", Odd())[0]
    assert got.answer.startswith("What speaks for it most: ") and "Canon" not in got.answer


def reviewer(answer):
    class Sorts(Model):
        async def stream(self, messages, **more):
            if messages[-1].content.startswith("A buyer or user reads"):
                yield answer
                return
            async for x in super().stream(messages, **more):
                yield x

    return rr._Reporter("review", Sorts(), "the Sony FX3", "", rp._pages([("a.org", "FX3", "https://a.org/x", None, ["The camera records in 4K and has a fan. " * 12])]), papers.TODAY, lambda: False, None)


GOOD, BAD = ["It records in 4K up to 120p [1]."], ["There is no electronic viewfinder [1].", "It offers 16-bit RAW output via HDMI [1].", "The camera has a rear screen [1]."]


@pytest.mark.parametrize(
    ("answer", "good", "bad"),
    [
        ("1 +\n2 -\n3 +\n4 0", [GOOD[0], BAD[1]], [BAD[0]]),  # a strength among the weaknesses, and one that says nothing
        ("1. +\n2. \u2212\n3. -\n4. -", GOOD, BAD),
        ("1 +\n2 -", GOOD, BAD),  # half an answer changes nothing
        ("They are all fine.", GOOD, BAD),
        ("1 +\n2 +\n3 +\n4 +", GOOD, BAD),  # a review without a weakness is none
    ],
)
def test_strengths_and_weaknesses_stand_on_their_side(answer, good, bad):
    assert asyncio.run(reviewer(answer)._sides(GOOD, BAD)) == (good, bad)


def test_whom_it_suits_is_not_said_twice():
    verdict = "The FX3 is a compact, low-light capable cinema camera with professional audio. It suits documentary, news, and independent filmmakers who need a small, audio-ready tool, but it is not ideal for photographers or vloggers who require a viewfinder or higher resolution."
    assert rr._echoes("The FX3 suits documentary, news, and independent filmmakers who need a compact, low-light capable cinema camera with professional audio. It is less suitable for photographers or vloggers who require an electronic viewfinder or higher resolution [1].", verdict)
    assert not rr._echoes("The camera offers mounts on all sides except the port side, plus additional mounts on the handle, enabling versatile rigging without a cage [1].", verdict)


def test_one_example_is_not_typical():
    text = "In this example the lens with 25 megapixels reaches its sweet spot at an aperture of f/5.6, where it is sharpest. Most lenses are typically sharpest at an aperture of f/8 for landscapes. " + "Light bends around the blades of the lens and blurs the picture. " * 10
    w = rr._Reporter("summary", None, "aperture", "", rp._pages([("a.org", "Aperture", "https://a.org/x", None, [text])]), papers.TODAY, lambda: False, None)
    got = w._figures(["f/5.6 | typical sweet-spot aperture for many lenses [1]", "f/8 | typically the sharpest aperture for most lenses [1]", "25 | megapixels of the example with the lens [1]"])
    assert [n for n, _ in got] == ["f/8", "25"]


# ------------------------------------------------- the report on jazz, 27 December
@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("These elements made a music that was danceable, setting the stage for the collective improvisation of later bands [3].", "These elements made a music that was danceable [3]."),
        ("The unique history and cultural interaction in New Orleans set the stage for the development of early jazz [1].", ""),
        ("The band of 1895 set the stage for ragtime [1].", "The band of 1895 set the stage for ragtime [1]."),
        ("He set the stage lights himself [1].", "He set the stage lights himself [1]."),
    ],
)
def test_no_stage_is_set(said, want):
    assert rp._lean(said) == want


def test_nobody_goes_to_chicago_twice():
    old = "Louis Armstrong, summoned to Chicago in 1922 by King Oliver, brought a New Orleans feel to his Hot Five and Hot Seven recordings."
    assert rp._event_told("In 1922 Louis Armstrong was summoned to Chicago by King Oliver, and his Hot Five and Hot Seven recordings (1925-28) were popular.", old)
    assert not rp._event_told("In 1925 Louis Armstrong recorded with the Hot Five in Chicago for the Okeh label.", old)
    assert not rp._event_told("King Oliver hired Lil Hardin as the pianist of the Creole Jazz Band in 1922.", old)


def test_the_founding_of_the_city_is_no_milestone():
    rows = [["1718", "a", 1], ["1912-13", "b", 1], ["1922", "c", 1], ["1950s", "d", 1]]
    assert rr._in_time(rows) == rows[1:]
    close = [["1881", "a", 1], ["1904", "b", 1], ["1914", "c", 1], ["1999", "d", 1]]
    assert rr._in_time(close) == close and rr._in_time([["x", "a", 1]] * 4) == [["x", "a", 1]] * 4


def test_it_says_which_part_it_covers():
    r = rr.Report("report", "The History of Jazz", scope="New Orleans from 1895 to 1927", read_on="December 27, 2026")
    assert r.doc().under.endswith("covers New Orleans from 1895 to 1927") and "It covers New Orleans from 1895 to 1927." in r.html()
    assert "covers" not in rr.Report("report", "The History of Jazz").doc().under
