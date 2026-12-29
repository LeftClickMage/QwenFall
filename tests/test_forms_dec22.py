"""Forms with the user's own details (details.py, brain/forms.py), 22 December: on a made-up job page the small model
typed "John" and "Doe". The people, the companies and the pages here are made up."""

import asyncio

import pytest

from test_sheet_dec22 import H, W, Site, control, text

from tantis import details
from tantis.brain import forms

SAM = details.read(
    """# mine
First name: Sam
Last name: Rivers
Phone: 555 0100
State: IN
Country: USA
Degree: BS
GPA: 3.7
Legally authorized to work: Yes
Need sponsorship: No
Are you available for an internship this summer?: Yes
Email:
"""
)


@pytest.mark.parametrize(
    ("label", "value"),
    [("Legal First Name*", "Sam"), ("Last Name", "Rivers"), ("Full name", "Sam Rivers"), ("Phone Number", "555 0100"), ("Overall Result (GPA)", "3.7"),
     ("State Select One Required", "IN"), ("Will you now or in the future require sponsorship for employment visa status?", "No"),
     ("Are you legally authorized to work in the United States?", "Yes"), ("Are you available for a summer internship?", "Yes"),
     ("Email Address", ""), ("Middle Name", ""), ("Why do you want to work here?", ""), ("Phone Extension", ""), ("Company", "")],
)  # fmt: skip
def test_only_what_they_gave(label, value):
    assert details.value_for(label, SAM) == value


@pytest.mark.parametrize(
    ("said", "got"),
    [("My GPA is 3.7 and my phone number is 555 0100", {"gpa": "3.7", "phone": "555 0100"}),
     ("Apply to this job, my name is Sam Rivers", {"full name": "Sam Rivers"}),
     ("I go to Example State University and I don't need sponsorship", {"school": "Example State University", "sponsorship": "No"}),
     ("I'm authorized to work", {"authorized": "Yes"}), ("My favorite color is blue", {}), ("Apply to this internship", {})],
)  # fmt: skip
def test_what_they_say_about_themselves(said, got):
    assert details.said(said) == got


def test_the_file(tmp_path):
    file = details.make_file(str(tmp_path / "data"))
    assert file.read_text() == details.TEMPLATE and file.stat().st_mode & 0o077 == 0
    file.write_text("First name: Sam\n")
    assert details.make_file(str(tmp_path / "data")).read_text() == "First name: Sam\n"  # never written over
    memory = "Recent tasks:\nmy GPA is 1.0\nStated preferences: remember that my GPA is 3.7 | I prefer dark mode"
    assert details.load(str(tmp_path / "data"), memory) == {"first name": "Sam", "gpa": "3.7"}
    assert details.load(str(tmp_path / "nothing")) == {}


@pytest.mark.parametrize(
    ("said", "form"),
    [("Apply to this internship for me", True), ("apply for this job", True), ("Fill out this form", True), ("Can you fill in my information on this page?", True),
     ("finish this job application", True), ("Apply here", True), ("Help me apply to this co-op", True), ("Fill this out", True), ("continue the application", True),
     ("Write a cover letter for this job", False), ("Apply the warm filter", False), ("How do I apply for this job?", False), ("Find me an internship to apply to", False),
     ("Fill in the answers of this quiz", False), ("Open the application folder", False), ("apply this LUT", False), ("Finish this homework", False)],
)  # fmt: skip
def test_a_form_or_not(said, form):
    assert forms.form_request(said) is form


@pytest.mark.parametrize(
    ("label", "typed", "stops"),
    [("First Name", "John", True), ("First Name", "Sam", False), ("Phone Number", "(555) 0100", False), ("Phone Number", "123 456 7890", True),
     ("Email", "john@example.com", True), ("Search", "John", False), ("GPA", "4.0", True), ("Comments", "Hello", False)],
)  # fmt: skip
def test_a_model_makes_nobody_up(label, typed, stops):
    assert details.not_theirs(label, typed, "Fill out this form", SAM) is stops


def test_options_said_another_way():
    names = ["Canada", "United Kingdom", "United States of America"]
    assert forms.pick_option("United States", names) == 2 and forms.pick_option("United", names) is None
    assert forms.other_words("IN", "State") == ["indiana"] and forms.pick_option("indiana", ["Illinois", "Indiana"]) == 1
    assert "bachelors" in forms.other_words("BS", "Degree") and forms.pick_option("bachelors", ["Bachelor's", "Master's"]) == 0
    assert forms.pick_option("Yes", ["Yes", "No"]) == 0 and forms.pick_option("Maybe", ["Yes", "No"]) is None


@pytest.mark.parametrize(
    ("said", "sure", "maybe"),
    [("yo just plug my info into this thing on the screen", True, True), ("Populate this form with my info", True, True), ("Finish this for me", False, True),
     ("Do the rest of it please", False, True), ("Would you be so kind as to move forward with this enrollment?", False, True), ("What is due on this application?", False, False),
     ("fill the mask to cut out the subject", False, False), ("Finish the next 5 exercises on this page", False, False)],
)  # fmt: skip
def test_a_loose_wording_counts_when_a_form_is_there(said, sure, maybe):
    assert forms.form_request(said) is sure and (sure or forms.may_be_form(said)) is maybe
    p = Job(said, lambda _: [text("Welcome to our products", 80, 200), control("AXTextField", "Search", 80, 240)], None)
    p.form_details = SAM
    assert asyncio.run(p._work_form(p.frame, 1)) == ""  # no form on this page


def test_labels_in_the_rows_of_a_table():
    page = [text("Summer Program Registration", 330, 150, 280, 26)]
    for i, name in enumerate(["First name *", "Emergency contact name *", "ZIP"]):
        page += [text(name, 340, 200 + 39 * i, 9 * len(name)), control("AXTextField", "", 560, 196 + 39 * i, 260, 26)]
    got = forms.read_fields(page, W, H)
    assert [(f.label, f.required) for f in got] == [("First name *", True), ("Emergency contact name *", True), ("ZIP", False)]


def test_a_list_to_search_in():
    """Greenhouse: what was picked is a text in the box; "No" is also in the label's "now"."""
    asked = "Will you now or in the future require visa sponsorship?*"
    page = [text(asked, 360, 200, 400), dict(role="AXComboBox", label=asked, value="", x=370, y=262, w=600, h=20, enabled=True)]
    (f,) = forms.read_fields(page, W, H)
    assert (f.kind, f.value, f.required) == ("popup", "", True)
    (f,) = forms.read_fields([page[0], text("No", 370, 240, 20), page[1]], W, H)
    assert f.value == "No"


def job(p):
    """Apply, by hand or with a resume, two pages, and a page to look it over."""
    v = p.values
    if p.n == 1:
        return [text("Robotics Intern", 80, 150), control("AXButton", "Apply", 80, 220)]
    if p.n == 2:
        return [
            text("Start Your Application", 420, 200, layer="dialog"),
            *(control("AXButton", t, 420, 260 + 60 * i, 400, 40, layer="dialog") for i, t in enumerate(["Autofill with Resume", "Apply Manually"])),
        ]
    foot = [control("AXButton", "Back", 1100, 850), control("AXButton", "Submit" if p.n == 5 else "Save and Continue", 1240, 850, 160)]
    if p.n == 3:
        out = [
            text("First Name", 80, 170), text("*", 160, 170, 8), control("AXTextField", "First Name *", 80, 196, 400, value=v.get("First Name *", "")),
            text("Middle Name", 80, 250), control("AXTextField", "Middle Name", 80, 276, 400, value=v.get("Middle Name", "")),
            text("State", 80, 330), text("*", 120, 330, 8),
            control("AXPopUpButton", f"State {v.get('state', 'Select One')} Required", 80, 356, 400),
        ]  # fmt: skip
        if p.focus == "state":
            out += [text(s, 92, 392 + 36 * i, 200, layer="menu") for i, s in enumerate(["Illinois", "Indiana", "Iowa"])]
        return out + foot
    if p.n == 4:
        return [text("Are you legally authorized to work in the United States?*", 80, 200, 500), *(x for i, c in enumerate(["Yes", "No"]) for x in (control("AXRadioButton", c, 80 + 90 * i, 232, 14, 14, value="1" if v.get("auth") == c else "0"), text(c, 100 + 90 * i, 230, 40))), *p.extra, *foot]  # fmt: skip
    return [text("Review", 80, 170), *foot]


class Job(Site):
    extra = ()

    def do(self, line):
        if line.startswith("click") and self.focus == "state":  # the open list is of texts
            y = round(int(line.split()[2]) * H / 1000)
            self.did.append(line)
            self.values["state"], self.focus = ["Illinois", "Indiana", "Iowa"][(y - 392) // 36], None
            return self.refresh()
        return super().do(line)

    def pressed(self, hit):
        name = hit["title"]
        assert name not in ("Submit", "Autofill with Resume") and hit["role"] != "AXCheckBox"
        if hit["role"] == "AXTextField":
            self.focus = name
        elif hit["role"] == "AXPopUpButton":
            self.focus = "state"
        elif hit["role"] == "AXRadioButton":
            self.values["auth"] = name
        elif name != "Back":
            self.n += 1
            self.focus = None

    async def fill(self):
        for turn in range(1, 60):
            lines = await self._work_form(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and not line.startswith("scroll"):
                    self.do(line)
            if not lines or self._form.stage == "over":
                break
        return next(x for x in self.did if x.startswith("answer"))


@pytest.fixture(autouse=True)
def pictures(monkeypatch):
    monkeypatch.setattr("tantis.brain.steps.same_picture", lambda a, b, *_: a.jpeg == b.jpeg)


def test_an_application_up_to_the_last_step():
    p = Job("Apply to this internship for me", job, None)
    p.form_details, p.details_file = SAM, "~/.tantis/my-details.txt"
    said = asyncio.run(p.fill())
    assert p.values == {"First Name *": "Sam", "state": "Indiana", "auth": "Yes"} and p.n == 5
    assert "Submit" in said and "is yours" in said and "Middle Name" in said


def test_it_stops_at_what_it_does_not_know():
    p = Job("Apply to this internship for me", job, None)
    p.form_details = {"state": "Indiana"}
    said = asyncio.run(p.fill())
    assert p.n == 3 and "First Name *" not in p.values
    assert "These need you:\\n- First Name" in said


def test_a_box_that_agrees_is_the_users():
    p = Job("Apply to this internship for me", job, None)
    p.form_details = SAM
    p.extra = (control("AXCheckBox", "I have read and consent to the terms *", 80, 320, 14, 14, value="0"),)
    said = asyncio.run(p.fill())
    assert p.n == 4 and "only you can tick" in said


def test_a_signature_is_the_users():
    p = Job("Fill out this form", job, None)
    p.form_details = {**SAM, "full name": "Sam Vale"}
    p.extra = (text("Signature *", 80, 320), control("AXTextField", "Signature *", 80, 346, 400))
    said = asyncio.run(p.fill())
    assert p.n == 4 and "Signature *" not in p.values and "yours to sign" in said


def test_a_signature_they_gave_for_it_is_written():
    p = Job("Fill out this form", job, None)
    p.form_details = {**SAM, "full name": "Sam Vale", "signature": "S. Vale"}
    p.extra = (text("Signature *", 80, 320), control("AXTextField", "Signature *", 80, 346, 400))
    asyncio.run(p.fill())
    assert p.values.get("Signature *") == "S. Vale"


def test_enter_manually_beside_the_fields_is_the_resumes():
    """22 December: it was taken for "Apply Manually" and pressed 17 times."""
    page = [text("First Name*", 80, 200), control("AXTextField", "First Name*", 80, 226, 400), *(control("AXButton", t, 80 + 130 * i, 300) for i, t in enumerate(["Attach", "Enter manually"]))]
    p = Job("Apply to this internship for me", lambda p: [{**el, "value": p.values.get(el.get("title"), "")} if el["role"] == "AXTextField" else el for el in page], None)
    p.form_details = SAM
    said = asyncio.run(p.fill())
    assert p.values == {"First Name*": "Sam"} and "Your resume" in said and not any("manually" in d for d in p.did)


def test_a_password_is_never_its_business():
    p = Job("Apply to this internship for me", lambda _: [text("Password", 80, 300), control("AXTextField", "Email Address", 80, 240), control("AXButton", "Sign In", 80, 400)], None)
    p.form_details = SAM
    assert "leave passwords to you" in asyncio.run(p.fill()) and not p.values
    assert (W, H) == (1440, 900)


def el(role, x, y, w=300, h=30, **kw):
    return dict(role=role, x=x, y=y, w=w, h=h, enabled=True, **kw)


def test_the_words_over_another_field_are_that_one_s():
    """22 December: "No", for the sponsorship, was typed into the box for the salary, which has its name inside."""
    page = [
        el("AXStaticText", 270, 200, 500, 18, value="Will you now or in the future require sponsorship?"),
        el("AXPopUpButton", 270, 224, value="-- Please select --"),
        el("AXTextField", 270, 272, placeholder="What are your salary expectations?", value=""),
    ]
    one, two = forms.read_fields(page, 1440, 900)
    assert details.kind_of(one.label) == "sponsorship" and one.kind == "popup" and not one.value
    assert details.kind_of(two.label) == "salary"


def test_a_short_name_far_to_the_left_of_its_list():
    page = [el("AXStaticText", 270, 206, 60, 18, value="Country"), el("AXPopUpButton", 586, 200, title="Select...")]
    (one,) = forms.read_fields(page, 1440, 900)
    assert one.label == "Country" and not one.value


def test_the_names_of_the_fields_below_are_no_lines_of_a_list():
    box = el("AXPopUpButton", 270, 200, title="Select...")
    below = [el("AXStaticText", 270, 260 + 40 * i, 200, 18, value=v) for i, v in enumerate(["Major", "GPA"])]
    was = {forms._spot(t) for t in below}
    assert forms.list_lines(below, box, 900, was) == []
    lines = [el("AXStaticText", 280, 236 + 36 * i, 200, 30, value=v) for i, v in enumerate(["Home", "Mobile"])]
    assert [x["value"] for x in forms.list_lines([*below, *lines], box, 900, was)] == ["Home", "Mobile"]


@pytest.mark.parametrize(
    ("label", "kind"),
    [("Given Name(s)*", "first name"), ("College / University Name", "school"), ("Current GPA (out of 4.0)", "gpa"), ("State/Region", "state"),
     ("Do you have the legal right to work in the U.S.?", "authorized"), ("Are you a current or former employee of Acme Robotics?", "previously worked"),
     ("Reference name", ""), ("Emergency contact phone", ""), ("Employer name", "current employer"), ("Most recent employer", "current employer"), ("Reason for leaving your employer", ""), ("Hiring manager name (if known)", ""), ("Social Security Number", "")],
)  # fmt: skip
def test_more_names_of_fields(label, kind):
    assert details.kind_of(label) == kind


def test_go_on_in_other_words():
    from tantis.brain.forms import just_go_on

    for said in ("I guess finish up here then", "ok keep going with the rest", "do the rest", "um just continue filling this out"):
        assert just_go_on(said), said
    for said in ("June 1", "I can start June 1", "yes", "open YouTube", "finish the video edit"):
        assert not just_go_on(said), said


@pytest.mark.parametrize(
    ("asked", "free", "sponsored"),  # for somebody who may work here without a sponsor, and for one who needs one
    [
        ("Are you legally authorized to work in the United States?", "Yes", "Yes"),
        ("Are you legally authorized to work in the United States without sponsorship?", "Yes", "No"),
        ("Are you legally authorized to work in the United States, or will you need sponsorship to do so?", "", ""),
        ("Will you now or in the future require sponsorship for an employment visa (e.g., H-1B)?", "No", "Yes"),
        ("Can you work in the United States without requiring visa sponsorship?", "Yes", "No"),
        ("Are you unable to work in the US without sponsorship?", "No", "Yes"),
        ("I will not require sponsorship to work in the United States", "Yes", "No"),
        ("Are you a U.S. citizen or permanent resident?", "", ""),
        ("Are you currently authorized to work in Canada?", "", ""),
        ("Have you ever been employed by, or applied to, Initech?", "", ""),
        ("Have you previously worked for Initech?", "No", "No"),
    ],
)
def test_questions_about_the_right_to_work(asked, free, sponsored):
    """22 December: the Yes for the user's own country went into "in Canada?", and "I will not require sponsorship" got No."""
    known = {"authorized": "Yes", "sponsorship": "No", "country": "USA", "previously worked": "No"}
    assert details.value_for(asked, known) == free
    assert details.value_for(asked, known | {"sponsorship": "Yes"}) == sponsored


def test_spoken_answers_about_the_right_to_work():
    canada, without = {"Are you currently authorized to work in Canada?": ["Yes", "No"]}, {"Are you legally authorized to work in the United States without sponsorship?": ["Yes", "No"]}
    assert details.replies("I'm authorized to work in the US", canada | {"Desired salary": []}) == {}
    assert details.replies("I need sponsorship", without | {"Desired salary": []}) == {next(iter(without)).lower(): "No"}
    assert details.replies("I don't need sponsorship", without | {"Desired salary": []}) == {next(iter(without)).lower(): "Yes"}


@pytest.mark.parametrize(("star", "page"), [("", 5), (" *", 4)])
def test_a_secret_number_is_typed_by_the_user(star, page):
    """It was said to belong into the file with the details, as the phone number does."""
    p = Job("Apply to this internship for me", job, None)
    p.form_details, p.details_file = {**SAM, "middle name": "Lee"}, "~/.tantis/my-details.txt"
    p.extra = (text(f"Social Security Number{star}", 80, 330), control("AXTextField", f"Social Security Number{star}", 80, 356, 400))
    said = asyncio.run(p.fill())
    assert p.n == page and "Type this in yourself: Social Security Number." in said
    assert "my-details.txt" not in said and "nothing for" not in said
