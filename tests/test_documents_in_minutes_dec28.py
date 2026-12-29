"""28 December, the owner: "I want the report done in 5 minutes instead of 24", for all that is written. The time went into reading the
same passages again for each part, into thinking about the checks, and into checking sentences that were then left out as told before.
Now the parts are written in one conversation, checked together, and what was told before goes first. The lamp is that of the paper's tests."""

import asyncio
import re

import pytest

import test_reports_dec27 as reports
import test_research_paper_dec26 as papers
from tantis.brain import reports as rr, research_paper as rp
from tantis.providers.base import Message


class Talks(reports.Model):
    """Keeps every request as a whole, with what was said before it."""

    def __init__(self, **more):
        super().__init__(**more)
        self.talks = []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        self.talks.append(list(messages))
        async for x in super().stream(messages, max_tokens=max_tokens):
            yield x


@pytest.fixture(scope="module")
def report():
    model = Talks()
    return asyncio.run(rr.write_report(model, "report", papers.SUBJECT, "", papers.pages(), papers.TODAY, lambda: False)), model


@pytest.fixture(scope="module")
def paper():
    model = Talks()
    return asyncio.run(rp.write_paper(model, papers.SUBJECT, "", papers.pages(), papers.TODAY, lambda: False)), model


@pytest.mark.parametrize("kind", ["report", "paper"])
def test_the_parts_are_one_conversation(kind, request):
    _, model = request.getfixturevalue(kind)
    parts = [t for t in model.talks if t[-1].content.startswith(("You write one section", "You write one part", "Now write the"))]
    first = next(i for i, t in enumerate(parts) if t[-1].content.startswith("Now write"))
    talk = [t for t in parts[first - 1 :] if t[-1].content.startswith("Now write") or t is parts[first - 1]]
    assert len(talk) >= 4
    for before, after in zip(talk, talk[1:], strict=False):  # what the model has read stays word for word: only then it need not read it again
        assert after[: len(before)] == before and len(after) == len(before) + 2 and after[-2].role == "assistant"
    rows = [line for line in re.findall(r"^- (.+)$", "\n".join(m.content for m in talk[-1] if m.role == "user"), re.M) if "lamp" in line and "measured" in line]
    assert len(rows) == len(set(rows)) > 15  # and no passage is given twice


def test_all_parts_are_checked_together(report):
    _, model = report
    order = [t[-1].content[:14] for t in model.talks]
    drafts = [i for i, x in enumerate(order) if x in ("You write one s", "Now write the ")][:4]
    assert min(i for i, x in enumerate(order) if x == "Each statement") > max(drafts)


def test_few_requests(report, paper):
    assert len(report[1].talks) <= 22 and len(paper[1].talks) <= 40


def test_a_long_conversation_begins_anew(monkeypatch):
    monkeypatch.setattr(rp, "TALK", 24_000)
    model = Talks()
    got = asyncio.run(rr.write_report(model, "report", papers.SUBJECT, "", papers.pages(), papers.TODAY, lambda: False))
    assert max(sum(len(m.content) for m in t) for t in model.talks) < 34_000 and got.words > 700
    again = [t for t in model.talks if t[-1].content.startswith("You write one section")]
    assert len(again) >= 2 and all(len(t) == 1 for t in again) and "do not say it again" in again[1][-1].content


def writer(texts=("The lamp was made in Orlo in 1977 by Ada Holt and it gives much light to the greenhouse.",), model=None):
    pages = rp._pages([(f"{i}.example", "Lamps", f"https://{i}.example/a", None, [t, "It has a brass hinge that was made by hand in the town of Orlo for many years. " * 5]) for i, t in enumerate(texts)])
    return rp._Writer(model, "lamps", "", pages, papers.TODAY, lambda: False, None)


def test_a_failed_part_leaves_the_conversation_as_it_was():
    class Silent:
        async def stream(self, messages, **_):
            yield ""

    w = writer(model=Silent())
    assert asyncio.run(w.draft(lambda: "first", "follow")) == "" and w.talk == []


def test_what_was_told_goes_before_it_is_checked():
    w = writer()
    one = "The lamp was made in Orlo in 1977 by Ada Holt for the greenhouse [1]."
    same = "In 1977 Ada Holt made the lamp in Orlo for the greenhouse [1]."
    other = "It gives much light to the greenhouse of the town [1]."
    assert w._new_only([[one], [same, "The hinge of the lamp was made by hand [1]."]]) == [[one], ["The hinge of the lamp was made by hand [1]."]]
    assert w._new_only([[one], [same, other]]) == [[one], [same, other]]  # "It" hangs on the sentence: that is decided when both are checked


# ------------------------------------------------------------------ told before
SWING = ["Large ensembles of 15-18 musicians performed precisely written arrangements designed primarily for large dance halls.", "The Swing Era of the 1930s and 1940s was a phase of jazz.", "This period saw jazz reach a national audience and become a cultural phenomenon.",
         "Count Basie developed a minimalist approach centered on rhythm and groove.", "Benny Goodman was the first to perform with a racially integrated band in 1938, and he launched a jitterbug craze."]  # fmt: skip


@pytest.mark.parametrize(("new", "told"), [
    ("Count Basie developed a more minimalist approach centered on rhythm and groove, and Benny Goodman was the first to perform with a racially integrated band in 1938.", True),
    ("The Swing Era of the 1930s-1940s saw jazz reach an audience, with large ensembles of 15-18 musicians performing precisely written arrangements designed primarily for large dance halls.", True),
    ("Benny Goodman performed at Carnegie Hall in 1938 with a racially integrated band and with Count Basie as a guest.", False),
    ("Large ensembles of 20 musicians performed precisely written arrangements for dance halls and the radio.", False),
])  # fmt: skip
def test_a_paragraph_that_tells_the_ones_before_it_again(new, told):
    assert bool(writer()._was_told(new, SWING)) is told


# ------------------------------------------------------------------ what the check may do to a sentence
@pytest.mark.parametrize(("said", "want"), [
    ("John McLaughlin and Zakir Hussain blend jazz with rock and funk, but Abdullah Ibrahim is not cited [4].", "John McLaughlin and Zakir Hussain blend jazz with rock and funk [4]."),
    ("The lamp was sold in Orlo, although its price is not mentioned in the source [2].", "The lamp was sold in Orlo [2]."),
    ("The lamp was sold in Orlo, but it was not repaired there [2].", "The lamp was sold in Orlo, but it was not repaired there [2]."),
    ("Ada Holt is not mentioned in the letters of the town [2].", "Ada Holt is not mentioned in the letters of the town [2]."),
])  # fmt: skip
def test_the_remarks_of_the_check_stay_out(said, want):
    assert rp._REMARK.sub("", said) == want


@pytest.mark.parametrize(("was", "now", "still"), [
    ("Modal jazz shifted the focus from scales to rapid chord changes [7].", "Modal jazz encouraged space in solos, shifting focus from scales to rapid chord changes [7].", True),
    ("Benny Goodman standardized ensemble instrumentation and arranging style [3].", "Fletcher Henderson standardized ensemble instrumentation and arranging style [3].", False),
    ("The first record was made in 1927 by the band [1].", "The first record was made in 1917 by the band [1].", False),
    ("Modal jazz let soloists improvise over scales [7].", "Modal jazz encouraged soloists to improvise over scales [7].", False),
])  # fmt: skip
def test_a_correction_that_corrects_nothing(was, now, still):
    assert rp._says_it_still(was, now) is still


@pytest.mark.parametrize(("said", "want"), [("Miles Davis released *Bitches Brew* (1970) [4].", "Miles Davis released Bitches Brew (1970) [4]."), ("It is 5*3*2 units wide [1].", "It is 5*3*2 units wide [1]."), ("**Bold** and *Kind of Blue*'s sound [1].", "Bold and Kind of Blue's sound [1].")])
def test_no_stars_in_the_text(said, want):
    assert rp._plain(said) == want


def test_the_thinking_is_measured_out():
    seen = []

    class Model:
        think_limit, reasoning_effort = 2500, "low"

        async def stream(self, messages, **_):
            seen.append((self.think_limit, len(messages)))
            yield "1. OK"

    w = writer(model=Model())
    asyncio.run(w.ask("One.", before=[Message("user", "a"), Message("assistant", "b")]))
    asyncio.run(w.ask("Two.", think=90))
    assert seen == [(rp.THINK, 3), (90, 1)]


@pytest.mark.parametrize("answer", ["1. The lamp was made in Orlo in 1977 by Ada Holt [1]", "1 The lamp was made in Orlo in 1977 by Ada Holt [1].", "1. OK", "1. The lamp was made in Orlo in 1977 by the maker Ada Holt [1]"])
def test_a_sentence_is_not_lost_for_its_full_stop(answer):
    """The check wrote right sentences out once more, without their full stop, and each of them was thrown away."""

    class Model:
        async def stream(self, messages, **_):
            yield answer

    got = asyncio.run(writer(model=Model()).read_again({(0, 0): "The lamp was made in Orlo in 1977 by Ada Holt [1]."}))
    assert re.fullmatch(r"The lamp was made in Orlo in 1977 by (the maker )?Ada Holt \[1\]\.", got[0, 0])


def test_what_others_hang_on_is_written_again_first():
    asked = []

    class Model:
        async def stream(self, messages, **_):
            asked.append(messages[-1].content)
            yield ""

    odd = "sailors painters bakers dancers farmers weavers miners tailors singers".split()
    rows = [["It has a hinge of brass and gives light [1].", *(f"Many {x} bought cheap copies from distant markets every winter [1]." for x in odd)], ["Quiet neighbours collected such things during long evenings [1].", "It was sold in Orlo for many years [1]."]]
    asyncio.run(writer(model=Model()).sure(rows, ""))
    told = asked[0].split("Passages")[0]
    assert "Quiet neighbours" in told and len(re.findall(r"^\d\. ", told, re.M)) == 8


# ------------------------------------------------------------------ as a report on batteries was printed, 28 December
def test_a_number_before_a_paragraph_goes_behind_its_first_sentence():
    rows = rp._Writer._rows("[4] Solid-state batteries offer higher energy density. They replace the liquid [3].")
    assert rows == [["Solid-state batteries offer higher energy density [4].", "They replace the liquid [3]."]]
    assert rp._cited_first("[1][2] They charge faster [3]. They last.") == "They charge faster [3]. They last."
    assert rp._cited_first("[1] He called it \u201ca new age.\u201d It was.") == "He called it \u201ca new age [1].\u201d It was."
    assert rp._cited_first("They charge faster [3].") == "They charge faster [3]."


@pytest.mark.parametrize("said, now", [
    ("a Panasonic prototype charged in 3 minutes [1]", "A Panasonic prototype charged in 3 minutes [1]."),
    ("solid-state cells are safer.", "Solid-state cells are safer."),
    ("iPhones were sold in 2007.", "iPhones were sold in 2007."),
    ("mRNA carries the plan.", "mRNA carries the plan."),
    ("pH rises.", "pH rises."),
])  # fmt: skip
def test_a_rewritten_sentence_begins_with_a_capital(said, now):
    assert rp._ended(said) == now


def _spelled(page: str, *texts: str):
    return rp._Spelled([rp._Page(1, rp.Reference(1, "A page", "example.org", "https://example.org"), [page])], "", list(texts))


@pytest.mark.parametrize("page, said, now", [
    ("Batteries for electric vehicles (EVs) are sold.", "Typical EV packs weigh more than EV motors.", "Typical electric vehicle (EV) packs weigh more than EV motors."),
    ("Electric vehicles (EV) are sold. An electric vehicle needs a battery.", "Many EVs use EV packs.", "Many electric vehicles (EVs) use EV packs."),
    ("The lithium-ion batteries (LIBs) lead.", "It is 250 Wh/kg for current LIBs, and LIBs age.", "It is 250 Wh/kg for current lithium-ion batteries (LIBs), and LIBs age."),
    ("Here the lithium-ion battery (LIB) leads.", "The current LIB is cheap.", "The current lithium-ion battery is cheap."),
    ("They ship liquefied natural gas (LNG) abroad.", "It sells LNG and LNG tanks.", "It sells liquefied natural gas (LNG) and LNG tanks."),
])  # fmt: skip
def test_a_short_form_is_written_out_in_its_number(page, said, now):
    assert _spelled(page, said)(said) == now


# ------------------------------------------------------------------ as a paper on jazz was printed, 28 December
@pytest.mark.parametrize("said, was, now", [
    ("South African jazz fused improvisation with marabi, but it does not discuss apartheid [2].", "South African jazz drew on marabi during apartheid [2].", "South African jazz fused improvisation with marabi [2]."),
    ("Jazz drew on many musical cultures, and notes that an alternative view is that it can absorb them [1].", "It absorbs diverse styles [1].", "Jazz drew on many musical cultures [1]."),
    ("The institute, founded in 1986, promoted younger musicians and that winners benefited from exposure [9].", "It promoted emerging talent [9].", "The institute, founded in 1986, promoted younger musicians [9]."),
    ("The treaty ended the lease, but it did not mention the canal [3].", "The treaty ended the lease, and it did not mention the canal [3].", "The treaty ended the lease, but it did not mention the canal [3]."),
    ("Bell said that the lamp was safe and that it was cheap [4].", "Bell called the lamp safe and cheap [4].", "Bell said that the lamp was safe and that it was cheap [4]."),
])  # fmt: skip
def test_what_a_correction_says_of_its_source_stays_out(said, was, now):
    assert rp._no_remarks(said, was) == now


def test_a_space_before_the_number():
    assert rp._plain("He made recordings\u30105\u2020L3\u3011.") == "He made recordings [5]."
    assert rp._plain("\u201cthe father of jazz\u201d[1][3], in 40%[2].") == "\u201cthe father of jazz\u201d [1][3], in 40% [2]."


def test_a_part_does_not_begin_with_this_period():
    w = writer(("Big names from this period include Ada Holt and Kid Marlow of Orlo. The lamp was sold in Orlo by Kid Marlow in 1981.",))
    rows = [["Big names from this period include Ada Holt and Kid Marlow of Orlo [1].", "The lamp was sold in Orlo by Kid Marlow in 1981 [1]."]]
    assert w._kept(rows, {(0, j): s for j, s in enumerate(rows[0])}, 200) == ["The lamp was sold in Orlo by Kid Marlow in 1981 [1]."]


def test_the_closing_parts_are_checked_together(paper):
    _, model = paper
    order = [t[-1].content for t in model.talks]
    at = lambda *begins: [i for i, x in enumerate(order) if x.startswith(begins)]  # noqa: E731
    checks, weighed, ends = at("Each statement"), at("You write the discussion"), at("This is a research paper")
    assert len(weighed) == 1 and len(ends) == 2 and ends[1] == ends[0] + 1  # a discussion is not asked for twice, the abstract follows the conclusion
    assert order[weighed[0] - 1].startswith("You write one part") and '"Introduction"' in order[weighed[0] - 1]
    assert min(i for i in checks if i > weighed[0]) and not [i for i in checks if ends[0] < i < ends[1]]


class Forgets(Talks):
    """Its second and third part hold nothing of the pages, the first time."""

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        said = messages[-1].content
        if re.match(r'Now write the part "(?:Light and Moisture|Where It Stands)"', said) and not any(said[:30] == m.content[:30] for m in messages[:-1]):
            self.talks.append(list(messages))
            yield "The Quillfeather brothers sold 88,000 lamps in 1912 [1]. They were made of 7,777 copper plates in 1874 [2]."
            return
        async for x in super().stream(messages, max_tokens=max_tokens):
            yield x


def test_a_part_that_was_lost_is_written_anew_and_not_left_out():
    model = Forgets()
    made = asyncio.run(rp.write_paper(model, papers.SUBJECT, "", papers.pages(), papers.TODAY, lambda: False))
    assert {"Light and Moisture", "Where It Stands"} <= {s.heading for s in made.sections} and "Quillfeather" not in made.text
    parts = [t[-1].content for t in model.talks if t[-1].content.startswith(("You write one part", "Now write the part"))]
    assert sum('"Light and Moisture"' in x[:200] for x in parts) == 2 and len(parts) <= 5 + 3 + 3 + 1  # the plan, two rounds at most, the introduction


def test_no_part_from_memory_when_the_pages_have_no_more():
    w = writer()
    w.evidence("lamp", new=True)
    assert asyncio.run(w.written("Lamps", "lamp", 160, "one", only_new=True)) == "" and not w.talk
