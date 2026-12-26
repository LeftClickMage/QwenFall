"""Settings > Apply with Simplify has a box for each common line of my-details.txt (ApplyDetails.swift). The brain must take
every name of a box for the same thing, or an answer typed there would never reach a form."""

import re
from pathlib import Path

import pytest

from qwenfall import details
from qwenfall.brain import apply
from qwenfall.brain.forms import Field

SWIFT = (Path(__file__).parents[1] / "app/Sources/QwenFallCore/ApplyDetails.swift").read_text(encoding="utf-8")
FIELDS = [(m[1], re.findall(r'"([^"]+)"', m[2] or "")) for m in re.finditer(r'^ {12}Field\("([^"]+)".*?(?:also: \[(.*?)\])?\),$', SWIFT, re.M)]


def test_every_name_of_a_box_is_the_same_line_for_the_brain():
    assert len(FIELDS) > 30
    for key, also in FIELDS:
        kinds = {name: next(reversed(details.read(f"{name}: made up"))) for name in (key, *also)}
        assert len(set(kinds.values())) == 1, kinds


def test_no_two_boxes_are_the_same_line():
    kinds = [next(reversed(details.read(f"{key}: made up"))) for key, _ in FIELDS]
    assert len(set(kinds)) == len(kinds), sorted(k for k in kinds if kinds.count(k) > 1)


def test_the_switch_that_sends():
    key = re.search(r'sends = Field\("([^"]+)"', SWIFT)[1]
    assert details.may_send(details.read(f"{key}: Yes")) and not details.may_send(details.read(f"{key}: No"))


def test_every_line_of_the_first_file_has_a_box():
    names = {n.lower() for key, also in FIELDS for n in (key, *also)}
    lines = [x.split(":")[0].lower() for x in details.TEMPLATE.splitlines() if x and not x.startswith("#")]
    assert [x for x in lines if x not in names] == []


# The menus. Each answer is tried on the lists of real forms, in the order of the menu ("" is a line that a list does not have).
CHOICES = (Path(__file__).parents[1] / "app/Sources/QwenFallCore/ApplyChoices.swift").read_text(encoding="utf-8")


def menu(name: str) -> list[str]:
    body = re.search(rf"static let {name}: \[Choice\] = \[\n(.*?)\n    \]\n", CHOICES, re.S)[1]
    return [details.DECLINED if m[0] == "decline" else m[2] or m[1] for m in re.finditer(r'\bdecline\b|Choice\("([^"]+)"(?:, "([^"]+)")?', body)]


FORMS = [
    ("yesNo", "Are you 18 years of age or older?", ["Yes", "No"]),
    ("hispanic", "Are you Hispanic or Latino?", ["Yes", "No", "Decline To Self Identify"]),
    ("phoneTypes", "Phone Device Type", ["Mobile", "Home", "Work"]),
    ("pronouns", "Pronouns", ["she/her/hers", "he/him/his", "they/them/theirs", "Prefer not to say"]),
    ("degrees", "Degree", ["High School", "Associate's Degree", "Bachelor's Degree", "Master's Degree", "Master of Business Administration (M.B.A.)", "Doctor of Philosophy (Ph.D.)"]),
    ("degrees", "Degree", ["High School", "Associates", "Bachelors", "Masters", "MBA", "PhD"]),
    ("howHeard", "How did you hear about us?", ["LinkedIn", "Indeed", "Handshake", "Glassdoor", "Company Website", "Other"]),
    ("howHeard", "How did you hear about us?", ["LinkedIn", "", "", "", "", "Other"]),
    ("genders", "Gender", ["Male", "Female", "Non-binary", "Decline To Self Identify"]),
    ("genders", "Gender identity", ["Man", "Woman", "Non-binary", "I prefer not to answer"]),
    ("races", "Race", ["American Indian or Alaskan Native", "Asian", "Black or African American", "Hispanic or Latino", "Native Hawaiian or Other Pacific Islander", "White", "Two or More Races", "Decline To Self Identify"]),
    ("races", "Race and Ethnicity", ["American Indian or Alaska Native (United States of America)", "Asian (United States of America)", "Black or African American (United States of America)", "Hispanic or Latino (United States of America)", "Native Hawaiian or Other Pacific Islander (United States of America)", "White (United States of America)", "Two or More Races (United States of America)", "I do not wish to answer. (United States of America)"]),
    ("races", "Race/Ethnicity", ["Native American or Alaska Native (Not Hispanic or Latino)", "Asian (Not Hispanic or Latino)", "Black or African American (Not Hispanic or Latino)", "Hispanic or Latino", "Native Hawaiian or Pacific Islander (Not Hispanic or Latino)", "White (Not Hispanic or Latino)", "Two or More Races (Not Hispanic or Latino)", "Decline to state"]),
    ("veteran", "Veteran Status", ["I am not a protected veteran", "I identify as one or more of the classifications of a protected veteran", "I don't wish to answer"]),
    ("veteran", "Veteran Status", ["I am not a protected veteran", "I am a protected veteran", "Decline To Self Identify"]),
    ("veteran", "Are you a protected veteran?", ["No", "Yes", "I do not wish to answer"]),
    ("disability", "Disability Status", ["No, I do not have a disability and have not had one in the past", "Yes, I have a disability, or have had one in the past", "I do not want to answer"]),
    ("disability", "Do you have a disability?", ["No, I Don't Have A Disability, Or A History/Record Of Having A Disability", "Yes, I Have A Disability, Or Have A History/Record Of Having A Disability", "I Don't Wish To Answer"]),
    ("disability", "Do you have a disability?", ["No", "Yes", "Prefer not to say"]),
]  # fmt: skip


@pytest.mark.parametrize(("name", "label", "lines"), FORMS)
def test_each_answer_of_a_menu_finds_its_line_on_a_form(name, label, lines):
    answers = menu(name)
    assert len(answers) == len(lines)
    f = Field(label, "popup", {"role": "AXPopUpButton"}, "")
    shown = [x for x in reversed(lines) if x]
    for answer, line in zip(answers, lines, strict=True):
        i = apply.pick(f, details.ways(answer), shown)
        assert i is not None and shown[i] == (line or "Other"), answer
        f.value = line or f.value
        assert not line or apply.agrees(f, details.ways(answer)), answer  # and a right one is not touched again


def test_the_states():
    states = menu("states")
    assert sorted(s.lower().replace(" ", "_") for s in states) == sorted(details.STATES.values())
    f = Field("State", "popup", {"role": "AXPopUpButton"}, "")
    for s in states:
        assert states[apply.pick(f, [s], states)] == s
