"""Answers to the numbered list of open questions."""

import json
import re
from pathlib import Path

import pytest

from qwenfall import details

YN = ["Yes", "No"]
ZONE = {"What timezone do you anticipate working in?": ["Eastern", "Central", "Mountain", "Pacific"], "Please email me about future job openings": YN}
NAME = {"Chosen Name": [], "Are you available to work full-time for 12 weeks in Summer 2027?": YN}
PLACE = {"Are you willing to work in-person for 12 weeks during the internship?": YN, "What is your top location preference?": ["Costa Mesa, CA (HQ)", "Ashville, OH"]}
FIVE = {
    "Are you a citizen or legal permanent resident of Cuba or Iran?": YN,
    "Have you ever worked for a U.S. government entity?": ["Yes, I do work/have worked for a U.S. government entity.", "No, I have never."],
    "Current Company": [], "Current Title": [], "Do you agree to the notice?": YN,
}  # fmt: skip
YEARS = {"How many years of experience do you have with Python?": [], "How many years of experience do you have with Java?": []}


@pytest.mark.parametrize(("open_", "text", "answers"), [
    (ZONE, "1. Eastern 2. No", ["Eastern", "No"]),
    (ZONE, "one eastern two no", ["Eastern", "No"]),
    (ZONE, "1 eastern, 2 no", ["Eastern", "No"]),
    (ZONE, "eastern and no", ["Eastern", "No"]),
    (ZONE, "no, and eastern", ["Eastern", "No"]),
    (ZONE, "number two is no", [None, "No"]),
    (ZONE, "Eastern, and no to the emails about future jobs", ["Eastern", "No"]),
    (NAME, "1. Sam 2. Yes", ["Sam", "Yes"]),
    (NAME, "the first one is Sam, the second one is yes", ["Sam", "Yes"]),
    (NAME, "first one Sam and second one yes", ["Sam", "Yes"]),
    (NAME, "for the first question Sam, and for the second question yes", ["Sam", "Yes"]),
    (NAME, "Sam, and yes", ["Sam", "Yes"]),
    (NAME, "call me Sam and yes I can work full time", ["Sam", "Yes"]),
    (PLACE, "yes, and Costa Mesa", ["Yes", "Costa Mesa, CA (HQ)"]),
    (PLACE, "Costa Mesa and yes", ["Yes", "Costa Mesa, CA (HQ)"]),
    (PLACE, "1 yes, 2 Ohio", ["Yes", "Ashville, OH"]),
    (PLACE, "yes and California", ["Yes", "Costa Mesa, CA (HQ)"]),
    (FIVE, "1. No 2. No 3. none 4. student 5. yes", ["No", "No", "none", "student", "Yes"]),
    (FIVE, "no, no, none, student, yes", ["No", "No", "none", "student", "Yes"]),
    (FIVE, "no to the first two and yes to the last one", ["No", "No", None, None, "Yes"]),
    (FIVE, "no to the first two, yes to the rest", ["No", "No", None, None, "Yes"]),
    (FIVE, "no to all of them", ["No", "No", None, None, "No"]),
    (FIVE, "3. Northwind 5. yes", [None, None, "Northwind", None, "Yes"]),
    (YEARS, "1. 3 years 2. 2 years", ["3 years", "2 years"]),
    (YEARS, "one 3 years, two 1 year", ["3 years", "1 year"]),
])  # fmt: skip
def test_answers_by_number_and_in_order(open_, text, answers):
    got = details.replies(text, open_, list(open_))
    assert [got.get(details.clean_label(q).lower()) for q in open_] == answers


@pytest.mark.parametrize("text", [
    "open my first email", "what is the second question", "go back to the first one", "skip it", "go on", "play the second video",
    "delete the last one", "open two tabs", "one moment please", "first open Safari and then play a song", "close all of them",
    "stop", "never mind", "1 more minute", "what does number two mean", "read me the last one", "wait, one second",
])  # fmt: skip
def test_other_words_are_no_answers(text):
    for open_ in (ZONE, PLACE, FIVE):
        assert details.by_number(text, open_, details._fits_there) == details.in_order(text, open_, details._fits_there, details.plausible) == {}, text


@pytest.mark.parametrize(("options", "text", "answer"), [
    (["Python 3", "Python 2", "Java", "C++", "C#"], "python three", "Python 3"),
    (["Python 3", "Python 2", "Java", "C++", "C#"], "C plus plus", "C++"),
    (["Python 3", "Python 2", "Java", "C++", "C#"], "python", None),
    (["Python 3", "Java", "C++"], "I'd say python", "Python 3"),
    (["Bachelors", "Masters", "PhD"], "bachelor's", "Bachelors"),
    (["Bachelors", "Masters", "PhD"], "the second one", "Masters"),
    (["Bachelors", "Masters", "PhD"], "option 3", "PhD"),
    (["Bachelors", "Masters", "PhD"], "the last one please", "PhD"),
    (["Yes, I have upcoming offer deadlines that you should be aware of.", "Not right now!"], "no", "Not right now!"),
    (["Yes, I have upcoming offer deadlines that you should be aware of.", "Not right now!"], "yes I do", "Yes, I have upcoming offer deadlines that you should be aware of."),
    (["Yes, I am available for the full period.", "No, I am not available for the full period."], "yes", "Yes, I am available for the full period."),
    (["Costa Mesa, CA (HQ)", "Ashville, OH"], "Costa Mesa", "Costa Mesa, CA (HQ)"),
    (["Eastern", "Central", "Mountain"], "eastern please", "Eastern"),
    (["Eastern", "Central", "Mountain"], "play some music", None),
    (["This year", "Next year"], "next", None),
    (["This year", "Next year"], "next year", "Next year"),
    (["This year", "Next year"], "go back", None),
    (["Open to anything", "Remote"], "open to anything", "Open to anything"),
    (["1", "2", "3"], "two", "2"),
    (["United States", "United States Minor Outlying Islands"], "united states", "United States"),
])  # fmt: skip
def test_one_question_with_choices(options, text, answer):
    got = details.replies(text, {"Pick one": options}, ["Pick one"]).get("pick one")
    assert got == answer


def test_one_question_that_wants_words():
    why = "In your own words, why are you interested in working at Lumen Capital?"
    long = "I am interested in this role because I have been building games since middle school, and I love how code and art come together in them. " * 7
    assert details.replies(long, {why: []}, [why]) == {details.clean_label(why).lower(): long.strip()}
    assert details.replies("open the second tab and look for the mail that they sent me yesterday about the job, then read it to me and close the window again, and after that play some music", {why: []}, [why]) == {}
    assert details.replies("none", {"Graduate School": []}, ["Graduate School"]) == {"graduate school": "None"}


def test_two_words_for_two_open_boxes():
    two = {"Current Company": [], "Current Title": []}
    assert details.replies("louder and faster", two, list(two)) == {}
    assert details.replies("Northwind and Intern", two, list(two)) == {"current company": "Northwind", "current title": "Intern"}


def test_a_whole_date_keeps_its_comma():
    q = "What is your graduation date?"
    for said in ("May 15, 2029", "May 15, 2029, and yes", "yes, May 15, 2029", "it's May 15, 2029 please"):
        assert details.replies(said, {q: []}, [q]) == {"what is your graduation date?": "May 15, 2029"}, said
    assert details.replies("5/15/2029 I think", {q: []}, [q]) == {"what is your graduation date?": "5/15/2029"}
    assert details.replies("May 2029", {q: []}, [q]) == {"what is your graduation date?": "May 2029"}


def test_several_choices_in_one_answer():
    a, b = "Please select all the languages you speak fluently.", "Which programming languages do you have experience with?"
    open_ = {a: ["English", "Spanish", "French"], b: ["Python", "Java", "C++"]}
    for said, one, two in (
        ("English and Spanish for the languages you speak, and Python, Java for the programming languages", "English, Spanish", "Python, Java"),
        ("1. English and Spanish 2. Python, Java, C++", "English, Spanish", "Python, Java, C++"),
        ("I speak English and Spanish, and I know Python and Java", "English, Spanish", "Python, Java"),
        ("English and Python, Java", "English", "Python, Java"),
    ):
        assert list(details.replies(said, open_, [a, b]).values()) == [one, two], said
    assert details.several("yes, no", ["Yes", "No"]) == ""
    assert details.several("Python and Rust", ["Python", "Java"]) == ""
    assert details.several("Research and Development", ["Research and Development", "Research", "Development"]) == ""


def test_one_answer_after_the_other():
    """24 December: 660 replies that gemma4:26b wrote to questions of real forms. Half of them were read right at first."""
    work, offers, area, libs = "Are you able to work 40 hours per week?", "Do you have any upcoming offer deadlines?", "Which area is your second choice?", "Which libraries are you proficient with? (select all)"
    yn, areas, some = ["Yes", "No"], ["Backend", "Frontend", "Mobile", "No preference"], ["PyTorch", "TensorFlow", "JAX"]
    for said, open_, want in (
        ("No. Yes.", {work: yn, offers: yn}, ["No", "Yes"]),
        ("uh no yes", {work: yn, offers: yn}, ["No", "Yes"]),
        ("Yes\nNo", {work: yn, offers: yn}, ["Yes", "No"]),
        ("um mobile yes", {area: areas, work: yn}, ["Mobile", "Yes"]),
        ("No. No. PyTorch, TensorFlow.", {work: yn, offers: yn, libs: some}, ["No", "No", "PyTorch, TensorFlow"]),
        ("No, I am not able to. No preference. Yes.", {work: yn, area: areas, offers: yn}, ["No", "No preference", "Yes"]),
        ("1. No 2. No 3. Yes", {work: yn, offers: yn, "Privacy": yn}, ["No", "No", "Yes"]),
        ("3. No. 1. Yes", {work: yn, offers: yn, "Privacy": yn}, None),
    ):
        got = details.replies(said, open_, list(open_))
        assert want is None or [got.get(details.clean_label(q).lower()) for q in open_] == want, said


def test_the_choices_are_found_in_what_is_said():
    libs, club, was = "Which libraries are you proficient with?", "Are you a member of any of these student groups?", "Do you currently or have you previously worked for us?"
    some, clubs, has = ["PyTorch", "TensorFlow", "JAX"], ["Rocket Club", "Satellite Club", "None of the above", "Other"], ["No", "Yes - Current Employee", "Yes - Previous Contractor"]
    for said, open_, q, want in (
        ("PyTorch and JAX", {libs: some}, libs, "PyTorch, JAX"),
        ("um Rocket Club Satellite Club uh Other", {club: clubs}, club, "Rocket Club, Satellite Club, Other"),
        ("None of the above, meaning I am not in the Rocket Club", {club: clubs}, club, "None of the above"),
        ("1. PyTorch 2. Yes - Previous Contractor", {libs: some, was: has}, was, "Yes - Previous Contractor"),
    ):
        assert details.replies(said, open_, list(open_)).get(details.clean_label(q).lower()) == want, said
    assert "JAX" not in str(details.replies("I'm not good with JAX", {libs: some, club: clubs}, [libs, club]))


def test_a_date_is_not_a_choice_of_its_month():
    months = "Which month did you last work for us?"
    q = "What is your ideal start date?"
    got = details.replies("June 1, 2027. January.", {q: [], months: ["January", "May", "June", "n/a"]}, [q, months])
    assert got == {details.clean_label(q).lower(): "June 1 2027", details.clean_label(months).lower(): "January"}


def test_a_job_title_and_no_command():
    q = "Current Title"
    for said, want in (("um camera assistant", "Camera Assistant"), ("I'm a barista", "Barista"), ("louder", None), ("faster", None), ("never mind", None), ("open the calculator", None), ("scroll down", None)):
        assert details.replies(said, {q: []}, [q]).get("current title") == want, said
    assert details.replies("six to nine months", {"How much experience?": ["3-5 months", "6-9 months", "10+ months"]}) == {"how much experience?": "6-9 months"}
    assert details.replies("No, I'm not available then.", {"I confirm my availability": ["Yes", "No"]}) == {"i confirm my availability": "No"}


def test_replies_as_people_say_them():
    """162 of the 660 replies written by gemma4:26b (24 December). Of the last 260, never looked at while the rules were made, 93 % of the answers were read right, 6 % asked again, 1 % wrong."""
    for line in (Path(__file__).parent / "data" / "reply_wordings.jsonl").read_text().splitlines():
        r = json.loads(line)
        got = details.replies(r["said"], r["open"], list(r["open"]))
        for q, a in r["want"].items():
            assert re.sub(r"\W+", " ", got.get(details.clean_label(q).lower(), "").lower()).strip() == re.sub(r"\W+", " ", a.lower()).strip(), (r["said"], q)


def test_the_no_to_one_question_is_not_the_next_one_s():
    q, kin = "Are you in your final year of study?", "Are you a close relative of a government official?"
    open_ = {q: ["Yes", "No", "Not sure"], kin: ["Yes, I am a relative of a government official.", "No, I am not a relative of a government official."]}
    got = details.replies("no um yes i am a relative of a government official", open_, [q, kin])
    assert got[details.clean_label(kin).lower()].startswith("Yes") and got[details.clean_label(q).lower()] == "No"


def test_the_longer_choice_that_was_said():
    zone, free, was = "What timezone do you anticipate working in?", "Please confirm your availability", "Have you ever worked for or provided services to us?"
    zones, times = ["Eastern", "Central", "Australian Eastern Daylight Time"], ["I am available for May 17–August 6, 2027", "I am not available"]
    has = ["Yes, currently employed or contracted", "Yes, formerly employed or contracted", "No, I have never worked for you"]
    got = details.replies("For the timezone, Australian Eastern Daylight Time, and for my availability, I am available for May 17–August 6, 2027.", {zone: zones, free: times}, [zone, free])
    assert got[details.clean_label(zone).lower()] == zones[2]
    summer = "Are you available to work full-time in Summer 2027?"
    for said, want in (("I was formerly employed or contracted, and I am not available in Summer 2027.", has[1]), ("I was not formerly employed or contracted, and yes I am available in Summer 2027", None)):
        got = details.replies(said, {was: has, summer: YN}, [was, summer]).get(details.clean_label(was).lower())
        assert got == want or want is None and not str(got).startswith("Yes, f"), (said, got)


def test_a_whole_page_of_answers_in_one_breath():
    """24 December, tried live: twelve numbered answers and seven in a row; the test scores and the second yes were lost."""
    sat, act = "Provide your best result on SAT", "Provide your best result on ACT"
    open_ = {"When did you graduate from High School?": ["2024", "2025"], sat: ["I don't have SAT score", "1401 - 1500", "1501 - 1600"], act: ["I don't have ACT score", "<30", "35", "36"], "Do you have any offers?": YN}
    got = details.replies("1. 2025 2. 1501 to 1600 3. I don't have an ACT score 4. No", open_, list(open_))
    assert [got.get(details.clean_label(q).lower()) for q in open_] == ["2025", "1501 - 1600", "I don't have ACT score", "No"]
    move = ["I am willing to relocate before starting employment.", "I am not willing to relocate before starting employment."]
    open_ = {"Which track are you strongest in?": ["Machine Learning", "Inference"], "May we contact your current employer?": YN, "Can you perform these functions of the job?": YN, "Please describe any need for a reasonable accommodation": [], "Do you live near our office or are you open to relocating?": move, "Are your answers true?": YN}
    got = details.replies("Machine learning, yes, yes, none, I am willing to relocate, yes", open_, list(open_))
    assert [got.get(details.clean_label(q).lower()) for q in open_] == ["Machine Learning", "Yes", "Yes", "none", move[0], "Yes"]
