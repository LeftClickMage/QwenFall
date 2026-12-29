"""What a report and a summary of 28 December had wrong when they were read."""

import asyncio
from datetime import date

import pytest

from tantis.brain import reports as rr, research_paper as rp

BODY = ["Together, these enable cold-climate heat pumps to maintain 100% heating capacity at 0 °F and operate down to -23 °F [1]."]


@pytest.mark.parametrize(
    "said, wrong",
    [
        ("Cold-climate heat pumps can deliver 100% heating capacity at –23 °F, even in extreme cold.", True),
        ("They keep 100% heating capacity at 0 °F.", False),
        ("They keep 100% heating capacity at –18 °C.", False),  # the same, in Celsius
        ("They work down to –23 °F.", False),
        ("Prices rose by 40% at once.", False),
    ],
)
def test_the_right_numbers_tied_together_wrongly(said, wrong):
    assert rp._elsewhere(said, BODY) is wrong


WAS = "Demonstrations show that the lamps can perform reliably in real homes [1]."


@pytest.mark.parametrize(
    "said, left",
    [
        ("Demonstrations show that the lamps can perform reliably in real homes. – none", "none"),
        ("Demonstrations show that the lamps can perform reliably in real homes. – OK", "OK"),
        ("Demonstrations show that the lamps can perform reliably in real homes [1] - Two lamps passed the test [1].", "Two lamps passed the test [1]."),
        ("Two lamps – a red and a blue one – passed the test [1].", "Two lamps – a red and a blue one – passed the test [1]."),
        ("OK", "OK"),
    ],
)
def test_a_check_that_writes_the_statement_out_first(said, left):
    assert rp._Writer._corrected(said, WAS) == left


def test_none_behind_the_statement_takes_it_away():
    class Solver:
        name, thinking = "x", ""

        async def stream(self, messages, **kw):
            yield f"1. {rp._CITE.sub('', WAS).replace(' .', '.')} – none"

    text = "The Orlo lamp is sold in many homes. Demonstrations show that the lamps can perform reliably in real homes. The lamp has two arms."
    pages = rp._pages([("lamps.example", "Lamps", "https://lamps.example", None, [text])])
    w = rp._Writer(Solver(), "lamps", "", pages, date(2026, 12, 28), lambda: False, None)
    assert asyncio.run(w.read_again({(0, 0): WAS})) == {(0, 0): ""}


def test_one_word_is_explained_once():
    old = "Homeowners are hesitant to switch because of what’s known as “temperature anxiety,” like the range anxiety of cars [5]."
    assert rp._term_told("Homeowners often hesitate to switch because of “temperature anxiety,” a concern that the house stays cold [5].", old)
    assert not rp._term_told("In 2025, 30 percent of homeowners named “temperature anxiety” as their reason [5].", old)
    assert not rp._term_told("The word “jazz” was printed in a report on a game.", "The word “jazz” was printed first in a report on a game.")


@pytest.mark.parametrize(
    "said, lean",
    [
        ("The source notes that a dual-fuel system may help in the coldest weeks [3].", "A dual-fuel system may help in the coldest weeks [3]."),
        ("The pump heats the home of a family in Boise, according to Davis [5].", "The pump heats the home of a family in Boise [5]."),
        ("Sales doubled in 2024, according to NASA [5].", "Sales doubled in 2024, according to NASA [5]."),
    ],
)
def test_whose_word_it_is_the_number_says(said, lean):
    assert rp._lean(said) == lean


def test_one_point_is_not_told_twice():
    assert rr._same_lead("Disease control", "Disease control success.") and not rr._same_lead("Lock system", "Disease control")
    first = rr.Report("summary", "", "", points=[("Disease control success.", "Mosquitoes were kept down during construction [1].")])
    second = rr.Report("summary", "", "", points=[("Disease control.", "Better sanitation made the work safer for all [1]."), ("Transfer.", "Panama took the canal over in 1999 [3].")])
    assert [lead for lead, _ in rr._joined(first, second).points] == ["Disease control success.", "Transfer."]


# ------------------------------------------------------------------ slips of form in a paper of four pages (28 December, 18:47)
def test_a_paper_cites_no_page_for_what_it_does_itself():
    said = "The paper traces the path of jazz from New Orleans to its institutions, then examines what followed [4][5]."
    assert rp._lean(said) == "The paper traces the path of jazz from New Orleans to its institutions, then examines what followed."
    theirs = "The paper reported a loss of 45% after ten years [3]."
    assert rp._lean(theirs) == theirs


@pytest.mark.parametrize(
    "said, begun",
    [
        ("The modal language also facilitated new scales [6].", "The modal language facilitated new scales [6]."),
        ("Also, the canal was widened [2].", "The canal was widened [2]."),
        ("It was not only loud but also fast [2].", "It was not only loud but also fast [2]."),
        ("The canal was widened [2]. It also grew [2].", "The canal was widened [2]. It also grew [2]."),
    ],
)
def test_a_section_does_not_begin_with_also(said, begun):
    assert rp._begun(said) == begun


@pytest.mark.parametrize(
    "said, tight",
    [
        ("initiatives like the Institute \u2014cemented its place", "initiatives like the Institute\u2014cemented its place"),
        ("icons \u2014 two of them \u2014 bridged styles", "icons \u2014 two of them \u2014 bridged styles"),
        ("icons\u2014two of them\u2014bridged styles .", "icons\u2014two of them\u2014bridged styles."),
    ],
)
def test_a_dash_has_a_space_on_both_sides_or_on_none(said, tight):
    assert rp._tight(said) == tight


@pytest.mark.parametrize(
    "said, begins",
    [
        ("It examines how rhythms met harmonies.", "This paper examines how"),
        ("The study traces the spread of jazz.", "This paper traces the"),
        ("It was a hot summer.", "It was a hot"),
    ],
)
def test_an_abstract_says_what_examines(said, begins):
    assert rp._IT_DOES.sub("This paper ", said).startswith(begins)


@pytest.mark.parametrize(
    "said, whole",
    [
        ("Likely remain a premium technology until 2030, when economies of scale converge [5].", False),
        ("Is expected to reach the market in 2027 [5].", False),
        ("Remains the most used type [1].", False),
        ("Will Smith opened the plant in 2020 [1].", True),
        ("May 2027 is the date of the first car [2].", True),
        ("Remains of the first plant were found in 1986 [1].", True),
        ("Likely buyers are owners of large cars [2].", True),
        ("Still, the price was high [2].", True),
    ],
)
def test_a_correction_that_lost_its_subject_is_no_sentence(said, whole):
    assert rp._lean(said) == (said if whole else "")


def test_a_figure_that_a_correction_ties_on_is_cut_off():
    was = "Solid-state batteries promise higher energy density and faster charging than all other packs [5][8]."
    said = "Solid-state batteries promise higher energy density and faster charging than lithium-ion packs, enabling 80% charge in 18 min for the Ioniq 5 [5][8]."
    assert rp._no_addition(said, was) == "Solid-state batteries promise higher energy density and faster charging than lithium-ion packs [5][8]."


def test_a_figure_that_was_put_right_stays():
    was, said = "The cell was charged quickly, reaching 80% in 12 minutes [5].", "The cell was charged quickly, reaching 80% in 15 minutes [5]."
    assert rp._no_addition(said, was) == said
    assert rp._no_addition("The canal opened in 1914 [2].", "The canal opened [2].") == "The canal opened in 1914 [2]."
