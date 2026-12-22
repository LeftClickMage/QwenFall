"""Dates that a form asks for in pieces: Workday's "MM" and "YYYY" boxes, a list of months beside a list of years.
Made on 22 December 2026 from made-up pages; no real application."""

import pytest

from qwenfall import details as d
from qwenfall.brain.forms import read_fields

KNOWN = {"graduation date": "05/2028", "start date": "May 18, 2027", "school": "Example State University"}


def text(value, x, y, w=150):
    return {"role": "AXStaticText", "value": value, "x": x, "y": y, "w": w, "h": 16}


def box(x, y, w=60, role="AXIncrementor", **more):
    return {"role": role, "x": x, "y": y, "w": w, "h": 30, "enabled": True, **more}


def read(*controls):
    return read_fields(list(controls), 1440, 900)


@pytest.mark.parametrize(
    ("label", "want"),
    [
        ("Graduation Year", "2028"), ("Expected graduation month", "05"), ("Graduation Date | year", "2028"), ("What year will you graduate?", "2028"),
        ("Year of graduation", "2028"), ("Start Date | day", "18"), ("Start date month", "05"), ("Expected Graduation Date", "05/2028"), ("Years of experience", ""),
    ],
)  # fmt: skip
def test_a_piece_of_a_date(label, want):
    assert d.value_for(label, KNOWN) == want


def test_nothing_is_made_up():
    assert d.date_part("June 1", "year") == "" and d.date_part("05/2028", "day") == "" and d.date_part("as soon as possible", "month") == ""
    assert [d.date_part("2027-05-18", p) for p in ("month", "day", "year")] == ["05", "18", "2027"]
    assert d.in_format("May 2028", "Graduation (MM/YYYY)") == "05/2028"
    assert d.in_format("05/2028", "MM/DD/YYYY") == ""  # which day?
    assert d.in_format("3.7", "MM/YYYY") == "3.7"


def test_two_boxes_under_one_name():
    fields = read(text("Expected Graduation Date *", 270, 300, 200), box(270, 324, label="Month", placeholder="MM"), box(350, 324, label="Year", placeholder="YYYY", value="0"))
    assert [(f.name, f.answer(KNOWN), f.value, f.required) for f in fields] == [("Expected Graduation Date", "05", "", True), ("Expected Graduation Date", "2028", "", True)]
    assert len({f.key for f in fields}) == 2


def test_two_lists_with_small_names_of_their_own():
    fields = read(
        text("Graduation Date (MM/YYYY)", 270, 300, 200), text("Month", 270, 324, 40), text("Year", 434, 324, 40),
        box(270, 340, 150, "AXPopUpButton", value="Month"), box(434, 340, 150, "AXPopUpButton", value="Year"),
    )  # fmt: skip
    assert [(f.answer(KNOWN), f.value) for f in fields] == [("05", ""), ("2028", "")]
    assert "May" in d.month_names("05") and "5" in d.month_names("05")


def test_to_is_the_graduation_only_beside_the_school():
    school = read(text("School or University", 270, 200), box(270, 220, 400, "AXTextField"), text("To (Actual or Expected)", 270, 300), box(270, 324, label="Month"), box(350, 324, label="Year"))
    assert [f.answer(KNOWN) for f in school] == ["Example State University", "05", "2028"]
    work = read(text("Company", 270, 200), box(270, 220, 400, "AXTextField"), text("To", 270, 300), box(270, 324, label="Month"), box(350, 324, label="Year"))
    assert [f.answer(KNOWN) for f in work] == ["", "", ""]


def test_what_is_missing_is_said_once_and_why():
    fields = read(text("Earliest start date *", 270, 300, 200), box(270, 324, label="Month"), box(350, 324, label="Year"))
    known = {"earliest start date": "June 1"}
    assert [f.answer(known) for f in fields] == ["06", ""]
    assert fields[0].lacks(known) == "" and "June 1" in fields[1].lacks(known)
    assert {f.name for f in fields} == {"Earliest start date"}


def test_a_search_box_holds_only_what_was_picked():
    """Workday: words, Return, and then one of the results. What is only typed is thrown away."""
    name, field = text("How Did You Hear About Us? *", 270, 300, 220), box(276, 330, 300, "AXTextField", placeholder="Search", value="LinkedIn")
    (f,) = read(name, field)
    assert f.kind == "popup" and f.searches and f.value == "" and f.required
    chip = [text("LinkedIn", 280, 322, 60), box(344, 320, 16, "AXButton", title="Remove LinkedIn")]
    (f,) = read(name, *chip, {**field, "y": 352, "value": ""})
    assert (f.label, f.value) == ("How Did You Hear About Us? *", "LinkedIn")


def test_a_box_that_shows_its_format_is_empty():
    (f,) = read(text("Graduation Date", 270, 300), box(270, 324, 200, "AXTextField", value="MM/DD/YYYY"))
    assert f.value == "" and f.kind == "text"
