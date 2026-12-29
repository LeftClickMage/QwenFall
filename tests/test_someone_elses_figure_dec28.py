"""A report on solid-state batteries, read on 28 December: BMW got the 749 miles that its page gives to a Mercedes, a section began with
"The main point of this section is that", and a paragraph with "These scenarios", which had been taken out before it."""

from datetime import date

import pytest

from tantis.brain import research_paper as rp

PAGE = [
    "Samsung SDI is working with BMW and others on an oxide-based design with a lithium-metal anode, and a pilot production line is running there.",
    "Its mass production is slated for 2027, and the company says that the cells will first go into cars of the upper class.",
    "Mercedes-Benz invested in Factorial Energy, whose pack has a quasi-solid electrolyte and a lithium-metal anode that needs constant pressure.",
    "A pneumatic actuator is needed to maintain that pressure in the pack over all of its life on the road.",
    "An EQS prototype has been driven 749 miles on a charge, demonstrating advanced vehicle integration of the cells.",
    "Stellantis also rolled out a Charger Daytona test vehicle that is powered by the same cells of the company.",
    "The new cells were shown in Munich in a BMW i7 as well, but that car received less publicity than the others did.",
]


@pytest.fixture
def judge():
    return rp._Judge(rp._pages([("cars.example", "Solid-state batteries", "https://cars.example/a", date(2026, 8, 6), PAGE)]), "solid-state batteries for electric cars")


@pytest.mark.parametrize(
    ("said", "left"),
    [
        ("BMW demonstrated a prototype pack that achieved 749 miles on a single charge [1].", ""),
        ("Samsung SDI is working with BMW on an oxide-based design, and BMW has demonstrated a pack that achieved 749 miles on a charge [1].", "Samsung SDI is working with BMW on an oxide-based design [1]."),
        ("An EQS prototype was driven 749 miles on a charge [1].", None),
        ("Mercedes-Benz invested in Factorial Energy, and the EQS prototype drove 749 miles on a charge [1].", None),
        ("Mercedes-Benz drove a prototype 749 miles on a charge [1].", None),  # it stands two sentences before
        ("A prototype has been driven 749 miles on a charge [1].", None),
        ("Samsung SDI plans mass production for 2027, and BMW showed the cells in Munich [1].", None),
        ("Volkswagen drove a prototype 749 miles on a charge [1].", None),  # a name that no page has is for other checks
    ],
)
def test_a_figure_of_someone_else(judge, said, left):
    assert judge._without_anothers(said) == (said if left is None else left)


def test_the_check_uses_it(judge):
    assert judge.judge("BMW demonstrated a prototype that has been driven 749 miles on a charge [1].") == ""
    assert judge.judge("An EQS prototype has been driven 749 miles on a charge [1].")


def test_the_main_point_is_told_without_saying_so():
    assert rp._lean("The main point of this section is that solid-state cells need new factories [9].") == "Solid-state cells need new factories [9]."
    assert rp._lean("The main point of the treaty was peace [2].") == "The main point of the treaty was peace [2]."


THAN = [
    "Solid-state batteries promise faster charging than the lithium-ion packs used in nearly every car on sale today, including the Ioniq 5, which hit 80 percent charge in 18 minutes.",
    "A credible path to mass-produced cells would mark a shift for an industry that has leaned on small changes in chemistry.",
    "The new telescope, which has a mirror of 6.5 metres, was launched in December from a port in South America.",
]


@pytest.mark.parametrize(
    ("said", "stays"),
    [
        ("Solid-state cells can achieve 80% charge in 18 minutes, matching packs such as the Ioniq 5 [1].", False),
        ("They enable 80% charge in just 18 minutes [1].", False),
        ("The Ioniq 5 reaches 80% charge in 18 minutes [1].", True),
        ("Solid-state cells may charge in 10 minutes, compared with 18 minutes for lithium-ion packs such as the Ioniq 5 [1].", True),
        ("They reach 80% charge in roughly 10 minutes, compared with 18 minutes for current lithium-ion packs [1].", True),
        ("Its mirror measures 6.5 metres and was launched in December [1].", True),  # no comparison
    ],
)
def test_a_figure_of_what_it_is_compared_with(said, stays):
    judge = rp._Judge(rp._pages([("cars.example", "Batteries", "https://cars.example/b", date(2026, 12, 25), THAN)]), "solid-state batteries for electric cars")
    assert judge._without_anothers(said) == (said if stays else "")


def test_only_the_end_of_a_comparison():
    assert rp._lean("95% for conventional LIBs [5].") == ""
    assert rp._lean("95% of the cells were made in Japan [5].") and rp._lean("40 in every 100 cells are lost in the first year [5].")


def test_a_range_is_no_correction():
    was = "Lower resistance decreases heat, enabling efficiencies that approach 95% versus 85\u201395% for conventional LIBs [5]."
    assert rp._Writer._corrected(was, was) == was
    assert rp._Writer._corrected("The canal was opened in 1914 by the two countries \u2013 none", "The canal was opened in 1914 by the two countries.") == "none"


@pytest.mark.parametrize(
    ("reply", "left"),
    [
        ("The statement is not supported; the sources only say that jazz fusion appeared in the late 1960s [1].", "Jazz fusion appeared in the late 1960s [1]."),
        ("This statement is unsupported.", ""),
        ("The statement of 1776 was signed in July [1].", None),
        ("Jazz fusion appeared in the late 1960s [1].", None),
    ],
)
def test_the_check_in_words_of_its_own(reply, left):
    m = rp._NOT_SUPPORTED.match(reply)
    if left is None:
        assert m is None
    else:
        rest = reply[m.end() :]
        assert rest[:1].upper() + rest[1:] == left


def test_what_is_copied_out_is_no_correction():
    was = "Jazz fusion joined improvisation with the rhythms of rock music [1]."
    copied = "Jazz fusion appeared in the late 1960s and early 1970s, combining jazz improvisation with the rhythms of rock music, electric instruments and a highly amplified stage sound, and during the 1960s and 1970s many musicians had only a basic understanding of Cuban and Brazilian music, and called what had such elements Latin tunes [1]."
    assert rp._copied_out(copied, was)
    assert not rp._copied_out("Jazz fusion joined improvisation with the rhythms of rock music and with electric instruments in the late 1960s [1].", was)
    assert not rp._copied_out(copied, copied.replace("Cuban and ", ""))


def test_sentences_that_broke_off():
    assert rp._lean("European instrumentation, and the synthesis of these elements in early jazz were [7].") == ""
    assert rp._lean("The style can raise the range, but specific range figures are not provided in the source [2].") == "The style can raise the range [2]."
    assert rp._lean("The band was the best of the city [7].")
