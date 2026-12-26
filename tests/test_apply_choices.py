"""Choices that say the user's answer in other words. The lists are those of real internship forms (24 December)."""

from pathlib import Path

import pytest

from qwenfall import details
from qwenfall.brain import apply, choices, forms
from qwenfall.brain.choices import by_meaning, by_what_they_are, months

SAM = details.read((Path(__file__).parent / "data" / "sam_rivers_details.txt").read_text())


def chosen(question, names, known=SAM):
    f = forms.Field(question, "popup", {}, known=known)
    value = details.value_for(question, known)
    i = apply.pick(f, details.ways(value), names) if value else by_what_they_are(question, names, known)
    return None if i is None else names[i]


@pytest.mark.parametrize(("question", "names", "right"), [
    ("What is your expected graduation date?", ["Spring 2028", "Fall 2028", "Spring 2029", "Fall 2029"], "Spring 2029"),
    ("What is your graduation date?", ["Earlier than Fall 2027", "Fall 2027", "Spring 2028", "Later than Summer 2028"], "Later than Summer 2028"),
    ("What is your expected graduation date?", ["December 2027/January 2028", "May/June 2028", "December 2028/January 2029", "May/June 2029"], "May/June 2029"),
    ("When are you expecting to graduate from your degree?", ["Graduating in 2027", "Graduating in 2028", "Graduating in 2029 or later"], "Graduating in 2029 or later"),
    ("Please confirm when you will complete your university studies.", ["Prior to December 2027", "December 2027 - August 2028", "December 2028 - August 2029"], "December 2028 - August 2029"),
    ("What is your anticipated graduation date?", ["Winter 2027", "Spring/Summer 2028", "Other"], "Other"),
    ("When do you graduate?", ["Graduated", "Before July 2027", "December 2027", "2028"], None),  # none of them is right
    ("When is your anticipated Graduation Month?", ["January", "March", "May", "June", "July"], "May"),
    ("What is your GPA?", ["3.6 - 4.0", "3.1 - 3.5", "3.0 or under"], "3.6 - 4.0"),
    ("What is your GPA", ["3.1 - 3.3 (out of 4.0)", "3.4 - 3.5 (out of 4.0)", "3.6 or above (out of 4.0)", "N/A"], "3.6 or above (out of 4.0)"),
    ("What is your cumulative GPA in percentage?", ["70% to 79%", "80% to 89%"], None),
    ("Work Authorization", ["I am authorized to work for any employer in the U.S.", "I require/will require sponsorship", "My status is tied to my current employer"], "I am authorized to work for any employer in the U.S."),
    ("Citizenship Status", ["(a) U.S. citizen or national of the United States", "(b) U.S. lawful permanent resident", "(c) Refugee under 8 U.S.C. 1157", "(e) Authorized to work in the U.S. on a visa"], "(a) U.S. citizen or national of the United States"),
    ("Have you ever worked for this company as an employee, intern or contractor?", ["I currently work here", "I have worked here before", "I have never worked here"], "I have never worked here"),
    ("Do you require visa sponsorship to work in the United States?", ["Yes, I do", "No, I do not require visa sponsorship"], "No, I do not require visa sponsorship"),
    ("Please select your current location.", ["United Arab Emirates", "United Kingdom", "United States", "Uruguay"], "United States"),
    ("Current Location", ["Canada - Ontario", "US - New Jersey", "US - New York"], "US - New Jersey"),
    ("Are you a student in F-1 status who plans to work pursuant to CPT or OPT?", ["Yes", "No"], "No"),
    ("Graduation Year", ["December 2027", "Spring 2028", "Other"], "Other"),
    ("Please confirm the season you are applying for.", ["Summer 2027"], "Summer 2027"),
    ("Candidate AI Usage Attestation:", ["I agree"], None),
    ("What are your preferred pronouns?", ["She/Her", "He/Him", "They/Them", "Prefer not to say"], "They/Them"),
    ("Are you currently enrolled in a university program?", ["Yes", "No"], "Yes"),
    ("What degree are you currently pursuing?", ["Bachelor's", "Master's", "PhD"], "Bachelor's"),
])  # fmt: skip
def test_the_choice_that_says_it(question, names, right):
    assert chosen(question, names) == right


@pytest.mark.parametrize("question", [
    "Are you attending the FSAE competition?", "Do you plan on pursuing a higher degree after graduation?",
    "What have you made that you are most proud of? This can be pre-college.", "When did you graduate from High School?", "What is your GPA (Graduate)?", "Are you currently pursuing a Master's degree?",
    "If you were offered full-time employment, when would you be able to start?", "In which location will you attend the conference?", "Do you require visa sponsorship to work in Singapore?",
])  # fmt: skip
def test_what_was_answered_wrongly_is_asked(question):
    assert details.value_for(question, SAM) in ("", "No") and "Singapore" not in question or details.value_for(question, SAM) == ""


def test_the_months_a_choice_stands_for():
    assert months("Spring 2029") & {12 * 2029 + 5} and not months("Fall 2029") & {12 * 2029 + 5}
    assert months("Jan - April 2028") == {12 * 2028 + m for m in (1, 2, 3, 4)}
    assert months("August 2026 - December 2026") == {12 * 2026 + m for m in range(8, 13)}
    assert not months("Other") and not months("Already graduated")


def test_a_choice_that_simplify_made_is_known_to_be_right():
    f = forms.Field("What is your expected graduation date?", "popup", {}, value="Spring 2029", known=SAM)
    assert apply.agrees(f, ["May 2029"])
    f.value = "Spring 2028"
    assert not apply.agrees(f, ["May 2029"])


def test_a_privacy_notice_is_agreed_to_once_for_all():
    assert details.asks_consent("I acknowledge that I have read the Northwind Candidate Privacy Notice.", ["I agree"])
    assert details.asks_consent("I certify that all information in this application is true, complete and accurate.", [])
    for own in ("Please review and acknowledge the Arbitration Agreement and Privacy Notice", "I understand that this position requires me to work on-site and agree to the terms",
                "Candidate AI Usage Attestation: I agree to the terms", "Do you agree to receive text messages under our privacy policy?"):  # fmt: skip
        assert not details.asks_consent(own, ["I agree"]), own


def test_an_answer_is_known_again_in_other_words_later():
    known = {**SAM, "are you willing to relocate for this role?": "Yes", "do you have any outstanding offers or deadlines?": "No"}
    assert details.value_for("Are you open to relocating for this position?", known) == "Yes"
    assert details.value_for("Do you currently have any offers from other firms or deadlines we should be aware of?", known) == "No"
    assert details.value_for("Will you require relocation assistance?", known) == ""


def test_a_job_abroad():
    assert details.asks_to_work_there("Are you legally authorized to work in the country in which you are applying?")
    assert not details.asks_to_work_there("Are you authorized to work in the United States?")
    assert apply._ABROAD.search("Toronto, Canada") and apply._AT_HOME.search("New York, NY")


def test_a_choice_by_meaning_needs_an_answer():
    assert by_meaning("What is your GPA?", [], ["3.0 - 4.0"], SAM) is None


def test_the_office_in_their_city():
    mine = ["New York, NY", "New York, New York"]
    for names, i in (
        (["San Francisco office", "New York office", "No preference"], 1), (["NYC office", "SF office", "Other"], 0), (["Chicago", "New York", "London"], 1),
        (["Chicago, IL", "New York, NY (HQ)"], 1), (["Austin", "South San Francisco", "No preference"], None), (["San Francisco, CA, United States", "New York City, NY, United States"], 1),
        (["No, but willing to relocate to NYC", "Yes, local to NYC"], None), (["New York", "NYC office"], None),
    ):  # fmt: skip
        assert choices.office(mine, names) == i, names
    assert choices.office(["San Francisco, CA"], ["South San Francisco", "SF office"]) == 1
    known = {"preferred work location": "New York, NY | New York, New York"}
    q = "Marlow has US offices in San Francisco and New York City, and we'd love to know where you'd most like to be based"
    assert choices.by_what_they_are(q, ["San Francisco office", "New York office", "No preference"], known) == 1
    for no in ("Other than the location posted, which other locations interest you?", "What is your current location?", "Are you based in New York?", "Where is your school located, campus or online?"):
        assert not choices.wants_office(no), no
    assert forms.pick_option("Undergraduate/Bachelors", ["Undergraduate/Bachelors", "Master's"]) == 0
    assert "Undergraduate/Bachelors" in forms.other_words("Bachelor's Degree", "Degree Type")
