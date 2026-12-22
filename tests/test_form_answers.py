"""What the user answers to the questions a form left open (details.replies), 22 December. The sentences are
gemma4:26b's, about made-up people. A value under the wrong question is worse than none."""

import json
from pathlib import Path

import pytest

from qwenfall import details as d
from qwenfall.wordings import without_ums

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "form_answers.jsonl").read_text().splitlines()]
OPEN = {
    "Desired salary": [], "Are you willing to relocate?": ["Yes", "No"], "Are you at least 18 years of age?": ["Yes", "No"], "Earliest start date": [],
    "Why do you want to work at Acme Robotics?": [], "Website": [], "Gender": ["Female", "Male", "I do not wish to answer"], "Reference name": [], "Reference phone number": [],
}  # fmt: skip


def read(text, open_, needed=()):
    now = d.said(text)
    found = d.replies(text, open_, needed)
    for q in open_:
        if (k := d.kind_of(q)) and k in now:
            found.setdefault(d.clean_label(q).lower(), now[k])
    return found


def test_every_answer():
    assert len(ROWS) > 300
    assert not [(r["said"], got) for r in ROWS if (got := read(without_ums(r["said"]), r["open"])) != r["answers"]]


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("put 25 an hour for the salary", {"desired salary": "$25 per hour"}),
        ("for the start date put 06/01/2027 and yes to relocating", {"earliest start date": "06/01/2027", "are you willing to relocate?": "Yes"}),
        ("I'm not willing to relocate", {"are you willing to relocate?": "No"}),
        ("for why do you want to work there, say I love robots and I grew up around machines", {"why do you want to work at acme robotics?": "I love robots and I grew up around machines"}),
        ("my reference is Jo Park and the reference phone number is 555 010 2222", {"reference name": "Jo Park", "reference phone number": "555 010 2222"}),
        ("choose I do not wish to answer for gender", {"gender": "I do not wish to answer"}),
    ],
)
def test_more_answers(said, want):
    assert d.replies(said, OPEN) == want


@pytest.mark.parametrize(
    "said",
    ["yes", "no", "No, stop", "play some music", "Open Spotify", "my website is slow", "find the email from Jo Park", "make a folder called Website",
     "search for the salary of an engineer", "what does this question mean", "scroll down", "Submit it", "text Jo Park that I'm late", "thank you"],
)  # fmt: skip
def test_no_answer_to_any_of_them(said):
    assert d.replies(said, OPEN) == {}


def test_a_yes_that_two_questions_wait_for_is_asked_about():
    two = ["Are you willing to relocate?", "Are you at least 18 years of age?"]
    assert d.which_one("yes", OPEN) == two and d.which_one("yes", OPEN, [two[0]]) == [] and d.which_one("open YouTube", OPEN) == []
    assert d.that_one("the relocation one", "Yes", OPEN) == {"are you willing to relocate?": "Yes"}
    assert len(d.that_one("both", "No", OPEN)) == 2
    assert d.unclear("20.", {"Hours per week": [], "Years of experience": [], "Reference name": []}) == ["Hours per week", "Years of experience"]
    assert d.that_one("the hours", "20", {"Hours per week": [], "Years of experience": []}) == {"hours per week": "20"}
    assert d.unclear("thank you", OPEN) == [] and d.unclear("open the door", OPEN) == []


def test_that_one():
    one = ["Why do you want to work at Acme Robotics?"]
    assert d.replies("for that one say I like engines and I want to learn", OPEN, one) == {one[0].lower(): "I like engines and I want to learn"}
    assert d.replies("for the first one put 25 an hour", OPEN) == {"desired salary": "$25 per hour"}


def test_a_model_s_line_has_to_be_in_the_user_s_words():
    text = "I'm good for thirty bucks and I could move"
    lines = "1 | thirty bucks\n2 | Yes\n4 | June 1\n8 | Jo Park\n9 | thirty bucks"
    assert d.from_model(lines, text, OPEN) in ({"desired salary": "30"}, {})  # nobody said June, or Jo Park
    assert d.from_model("4 | Northwind", "Northwind", OPEN) == {}  # no start date
    assert d.from_model("none", text, OPEN) == {}


@pytest.mark.parametrize("said", ["skip it", "leave it blank and go on", "I don't have one", "go on without it", "never mind that one", "it doesn't matter"])
def test_skip_it(said):
    assert d.SKIPS.match(said) and d.replies(said, OPEN) == {}


PAY_AND_PHONE = {"Expected hourly pay": [], "Reference phone number": [], "Last 4 digits of SSN": [], "Are you willing to relocate?": ["Yes", "No"]}


def test_a_private_number_is_never_guessed():
    """22 December: "555 010 7777" was typed under "Last 4 digits of SSN", the only field that was left."""
    ssn = {"Last 4 digits of SSN": []}
    for text in ("555 010 7777", "1234", "put 1234", "it's 1234", "it is 20"):
        assert d.replies(text, ssn, list(ssn)) == {}
        assert d.from_model(f"1 | {text}", text, ssn) == {}
    assert d.replies("the last four of my social are 1234", PAY_AND_PHONE) == {"last 4 digits of ssn": "1234"}
    assert d.replies("put 55501 for the ssn", PAY_AND_PHONE) == {}
    assert d.unclear("1234", ssn) == [] and d.named_by("1 | 1234", ssn) == []


def test_numbers_that_are_said_in_words():
    assert d.replies("I'd be happy making twenty four bucks an hour", PAY_AND_PHONE) == {"expected hourly pay": "24"}
    assert d.replies("five five five oh one oh oh one nine nine", PAY_AND_PHONE) == {"reference phone number": "5550100199"}
    assert d.in_digits("my GPA is three point seven two") == "my GPA is 3.72"
    assert d.in_digits("that one is for one of my friends") == "that one is for one of my friends"
    assert d.replies("20", PAY_AND_PHONE, ["Reference phone number"]) == {"expected hourly pay": "20"}  # no phone number
    assert d.replies("1234", PAY_AND_PHONE) == {}


def test_a_name_that_two_questions_want_is_asked_about():
    two = {"Employee referral name": [], "Hiring manager name (if known)": []}
    for n in (1, 2):
        assert d.from_model(f"{n} | Jo Park", "put Jo Park for the name", two) == {}
    assert d.unclear("put Jo Park for the name", two) == list(two)
    assert d.from_model("2 | Jo Park", "the manager I know is Jo Park", two) == {"hiring manager name (if known)": "Jo Park"}
    phones = {"Emergency contact phone": [], "Supervisor's phone": []}
    assert d.from_model("1 | 555 010 2222", "555 010 2222", phones) == {}
    for text in ("Dana Cole referred me", "I was referred by Dana Cole", "Dana Cole is the one who recommended me"):
        assert d.replies(text, two) == {"employee referral name": "Dana Cole"}


def test_what_they_say_about_themselves_goes_to_its_own_question():
    form = {"Are you a protected veteran?": [], "Gender Identity": [], "Race/Ethnicity": [], "Who referred you?": [], "Do you have a disability?": [], "Are you willing to relocate?": ["Yes", "No"], "Pronouns": []}
    for text, want in {
        "male": {"gender identity": "Male"}, "for gender put female": {"gender identity": "Female"}, "I'm a woman": {"gender identity": "Female"},
        "white": {"race/ethnicity": "White"}, "for ethnicity say asian": {"race/ethnicity": "Asian"}, "not a veteran": {"are you a protected veteran?": "No"},
        "no disability": {"do you have a disability?": "No"}, "they/them": {"pronouns": "they/them"}, "I'd rather not say my race": {"race/ethnicity": d.DECLINED},
        "male and not a veteran": {"gender identity": "Male", "are you a protected veteran?": "No"},
        "I don't want to relocate": {"are you willing to relocate?": "No"}, "I'd rather not relocate": {"are you willing to relocate?": "No"},
        "I'm a veteran": {}, "Jo Park": {}, "Asia Brown": {}, "Guy White": {},
    }.items():  # fmt: skip
        assert d.replies(text, form) == want, text
    assert set(d.replies("decline all of those", form)) == {"are you a protected veteran?", "gender identity", "race/ethnicity", "do you have a disability?", "pronouns"}
    assert d.unclear("Jo Park", form) == ["Who referred you?"]  # no gender, no race


def test_what_they_say_about_themselves_is_found_in_the_list():
    from qwenfall.brain.forms import other_words, pick_option

    vets = ["-- Please select --", "I am not a protected veteran", "I am a protected veteran", "I do not wish to answer"]
    ill = ["Yes, I have a disability, or have had one in the past", "No, I do not have a disability and have not had one in the past", "I do not want to answer"]

    def pick(value, label, names):
        return next((names[i] for v in (value, *other_words(value, label)) if (i := pick_option(v, names)) is not None), None)

    assert pick("No", "Are you a protected veteran?", vets) == vets[1]
    assert pick(d.DECLINED, "Are you a protected veteran?", vets) == vets[3]
    assert pick("No", "Do you have a disability?", ill) == ill[1]
    assert pick(d.DECLINED, "Do you have a disability?", ill) == ill[2]
    assert pick("Hispanic", "Race/Ethnicity", ["White (Not Hispanic or Latino)", "Hispanic or Latino", "Asian (Not Hispanic or Latino)"]) == "Hispanic or Latino"
    assert pick("Male", "Gender", ["Woman", "Man", "Decline to self-identify"]) == "Man"


def test_what_is_said_before_its_page_comes_is_kept():
    first = {"Most recent employer": [], "Are you 18 or older?": ["Yes", "No"]}
    for text, want in {"I'm male": {"gender": "Male"}, "white": {"ethnicity": "White"}, "I'm not a veteran": {"veteran": "No"}, "I don't have a disability": {"disability": "No"}, "I'm a veteran": {}}.items():
        assert d.about_me(text, first) == want, text
        assert d.replies(text, first) == {}, text
    assert d.about_me("I work at Northwind", {}) == {"current employer": "Northwind"}
    assert d.about_me("White", {"Last name": []}) == {}
    assert d.value_for("Gender Identity", {"gender": "Male"}) == "Male"
    assert d.replies("I work at Northwind and linkedin.com/in/samrivers", first | {"LinkedIn URL": []}) == {"most recent employer": "Northwind", "linkedin url": "linkedin.com/in/samrivers"}


def test_the_word_name_alone_names_nothing():
    two = {"Preferred Name": [], "Who referred you?": []}
    assert d.replies("the referral name is Dana Cole", two) == {"who referred you?": "Dana Cole"}
    assert d.replies("I go by Sammy", two) == d.replies("call me Sammy", two) == {"preferred name": "Sammy"}
    assert d.replies("the name is Dana Cole", two) == {}


def test_words_that_only_answer_are_not_given_to_the_planner():
    for text in ("I work at Northwind", "because I like it", "yes", "my manager is Jo Park", "put 24 for that", "the contact is Jo Park and Dana Cole", "Jo Park and Dana Cole", "24 an hour", "it's 24 an hour", "June 1st"):
        assert d.loose_answer(text), text
    for text in ("I want to watch a video", "make it quieter", "open YouTube", "I can't hear it", "I need to email Anna", "how do I fill this in?", "the video is too loud", "Open Safari", "Play Bohemian Rhapsody", "Next Video", "the last one is wrong", "the page is stuck"):
        assert not d.loose_answer(text), text


def test_other_requests_are_no_answers_while_a_form_waits():
    form = {"Preferred Name": [], "Who referred you?": [], "Desired salary": [], "Are you 18 or older?": ["Yes", "No"], "Why do you want to work here?": [], "Gender": [], "Race/Ethnicity": [], "Most recent employer": [], "Website": []}
    said = "volume 20|turn it up|next tab|play some music|search YouTube for black holes|open the White House website|open linkedin.com|play male version of the song|do I need a visa|thanks|speed it up|the video is too loud|I can't hear anything|which ones are left|did you submit it|submit the application|make a new note called Interview|what does protected veteran mean"
    for text in said.split("|"):
        assert not d.replies(text, form) and not d.about_me(text, form) and not d.loose_answer(text) and not d.unclear(text, form), text


def test_the_age_one():
    form = {"Most recent employer": [], "Are you 18 or older?": [], "Employee referral name": [], "Are you willing to relocate?": []}
    for text in ("for the age one say yes", "yes for the age question", "put yes for age"):
        assert d.replies(text, form) == {"are you 18 or older?": "Yes"}, text
