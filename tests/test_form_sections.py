"""Whose phone is it: the fields under "Reference 1", "Work Experience" and "Education" are not about the user.
22 December: their own number and address were typed there. Made-up names."""

import asyncio

import pytest
from test_forms_dec22 import SAM, Job, control, text

from qwenfall import details
from qwenfall.brain import forms

ME = {**SAM, "phone": "555 010 0199", "city": "Springfield", "country": "United States", "email": "sam@example.com", "school": "Example State University"}


def rows(*lines, top=150):
    """ "# Heading" or the name of a field, one under the other."""
    out, y = [], top
    for line in lines:
        if line.startswith("# "):
            out.append(text(line[2:], 80, y, 260))
            y += 40
        else:
            out += [text(line, 80, y, 200), control("AXTextField", "", 80, y + 22, 400)]
            y += 70
    return out


def answers(controls, before=("", "")):
    fields = forms.read_fields(controls, 1440, 900)
    forms.by_section(fields, forms._headings([c for c in controls if c["role"] == "AXStaticText"], fields), before)
    return {f.label: f.answer(ME) for f in fields}


def test_a_reference_has_a_phone_of_its_own():
    got = answers(rows("# Contact Information", "First Name", "Phone", "# Reference 1", "Name", "Phone", "Email", "# Additional Information", "City"))
    assert got == {"First Name": "Sam", "Phone": ME["phone"], "Reference 1: Name": "", "Reference 1: Phone": "", "Reference 1: Email": "", "City": "Springfield"}


def test_the_employer_and_the_school_are_somewhere_else():
    got = answers(rows("# Work Experience 1", "Company", "Phone Number", "Start Date", "# Education", "School", "City", "Major"))
    assert got["Education: City"] == got["Work Experience 1: Phone Number"] == got["Work Experience 1: Start Date"] == ""
    assert got["School"] == ME["school"]


def test_what_was_said_for_that_very_field_is_typed():
    """22 December: "Experience: Zip Code" got the user's own, as two words of three are the same."""
    controls = rows("# Experience", "Zip Code", "City")
    fields = forms.read_fields(controls, 1440, 900)
    forms.by_section(fields, forms._headings([c for c in controls if c["role"] == "AXStaticText"], fields))
    known = {**ME, "zip code": "46000", "experience: city": "Dayton"}
    assert [f.answer(known) for f in fields] == ["", "Dayton"]


def test_the_steps_of_the_application_are_no_headings():
    steps = [text(t, 80 + 220 * i, 110, 160) for i, t in enumerate(["My Information", "Work Experience", "References"])]
    assert answers(steps + rows("First Name", "Phone")) == {"First Name": "Sam", "Phone": ME["phone"]}
    side = [text(t, 20, 200 + 40 * i, 120) for i, t in enumerate(["Education", "References"])]
    moved = [{**c, "x": c["x"] + 500} for c in rows("First Name", "Phone")]
    assert answers(side + moved)["Phone"] == ME["phone"]
    # "References" is the name of a box here, and "your" is them.
    assert answers(rows("References", "Phone"))["Phone"] == ME["phone"]
    assert answers(rows("# Education", "What city do you live in?"))["What city do you live in?"] == "Springfield"


@pytest.mark.parametrize(("over", "typed"), [("Emergency Contact", {}), ("Contact Information", {"Phone": ME["phone"], "City": "Springfield"})])
def test_a_heading_that_was_scrolled_away_still_counts(over, typed):
    names = ["Relationship", "Phone", "City"]
    p = Job("Apply to this internship for me", lambda p: [{**c, "title": c["title"] or names[i // 2], "value": p.values.get(names[i // 2], "")} if c["role"] == "AXTextField" else c for i, c in enumerate(rows(*names))], None)
    p.form_details = {k: v for k, v in ME.items() if k in ("phone", "city")}

    async def page_text():
        return ["Apply", "Contact Information", "First Name", over, "Name", *names], []

    p.page_text, p._heads_above = page_text, {}
    said = asyncio.run(p.fill())
    assert p.values == typed and ("Emergency Contact: Phone" in said) is not bool(typed)


@pytest.mark.parametrize(
    ("label", "kind"),
    [("When are you available to begin employment?", "start date"), ("When will you complete your degree?", "graduation date"), ("When are you free for an interview?", ""),
     ("Are you able to work rotating shifts?", ""), ("Are you able to work a full-time schedule?", ""), ("Are you eligible to work overtime?", ""),
     ("Are you allowed to work on weekends?", ""), ("Are you able to work in the U.S.?", "authorized"), ("Are you eligible to work for any employer in the US?", "authorized")],
)  # fmt: skip
def test_able_to_work_shifts_is_not_the_right_to_work(label, kind):
    """22 December: Yes to rotating shifts, and the day of the graduation as the first day of work."""
    assert details.kind_of(label) == kind


def test_a_mobile_is_no_home_phone():
    assert details.value_for("Home Phone", {**ME, "phone type": "Mobile"}) == ""
    assert details.value_for("Home Phone", ME) == details.value_for("Mobile Phone", {**ME, "phone type": "Mobile"}) == ME["phone"]


def test_two_questions_side_by_side():
    """22 December: the question on the right was called "No", after the last choice of the one on the left."""
    page = []
    for x, asked in ((80, "Are you authorized to work in the United States?*"), (560, "Will you require sponsorship?*")):
        page += [text(asked, x, 200, 420), *(c for i, o in enumerate(["Yes", "No"]) for c in (control("AXRadioButton", "", x + 90 * i, 232, 14, 14, value="0"), text(o, x + 20 + 90 * i, 230, 30)))]
    fields = forms.read_fields(page, 1440, 900)
    assert [f.label for f in fields] == ["Are you authorized to work in the United States?*", "Will you require sponsorship?*"]
    assert [[n for n, _ in f.options] for f in fields] == [["Yes", "No"]] * 2


def test_a_star_inside_the_box_counts():
    (f,) = forms.read_fields([{**control("AXTextField", "", 80, 200, 400), "placeholder": "LinkedIn Profile (required)"}], 1440, 900)
    assert f.required


def test_a_page_that_refuses_and_goes_up_is_not_pressed_again():
    """22 December: "Save and Continue" twelve times, as the top of the page showed other fields than its end."""
    names = ["First Name", "Middle Name", "Fax", "Hobbies", "Favorite color", "Motto"]
    pressed = []

    def draw(p):
        shown = names[:3] if p.values.get("top", True) else names[3:]
        fields = [c for i, n in enumerate(shown) for c in (text(n, 80, 200 + 90 * i, 200), control("AXTextField", n, 80, 222 + 90 * i, 400, value=p.values.get(n, "")))]
        return [*fields, control("AXButton", "Save and Continue", 80, 700, 160)]

    class Refuses(Job):
        def pressed(self, hit):
            if hit["title"] == "Save and Continue":
                pressed.append(1)
                self.values["top"] = True
                self.values["tries"] = len(pressed)
            else:
                super().pressed(hit)

    p = Refuses("Apply to this internship for me", draw, None)
    p.form_details = {"first name": "Sam"}

    async def fill():
        for turn in range(1, 60):
            lines = await p._work_form(p.frame, turn)
            for line in lines.split("\n"):
                if line.startswith("scroll"):
                    p.values["top"] = False
                    p.refresh()
                elif line and not line.startswith(("answer", "done")):
                    p.do(line)
            if not lines or p._form.stage == "over":
                return lines

    said = asyncio.run(fill())
    assert len(pressed) == 1 and "does not go on" in said


def test_a_name_has_no_number_in_it():
    """22 December: "Sammy and Unit 4" was typed as the nickname."""
    open_ = {"Nickname": [], "Apt / Suite / Unit": []}
    assert details.replies("my preferred name is Sammy and Unit 4", open_) == {"nickname": "Sammy", "apt / suite / unit": "Unit 4"}


@pytest.mark.parametrize("at", [549, 562])
def test_a_picked_line_moves_the_box_away_from_its_name(at):
    """22 December: LinkedIn had been picked, and was reported as "not in its list"."""
    asked = text("How did you hear about this position? (required)", 270, at, 300)
    box = {**control("AXTextField", "", 591, 573, 300), "placeholder": "Search"}
    (f,) = forms.read_fields([asked, text("LinkedIn", 601, 544, 53), control("AXButton", "Remove LinkedIn", 654, 535, 14), box], 1440, 900)
    assert f.label.startswith("How did you hear") and f.value == "LinkedIn" and f.required


@pytest.mark.parametrize("has_website", [True, False])
def test_two_answers_and_one_field_is_above(has_website):
    """22 December: "I am 18 or older and my website is ...": the website was above the screen, was dropped, and not named."""

    def draw(p):
        name = ("Website" if has_website else "Hobbies") if p.values.get("top") else "Salary"
        return [text(name, 80, 300, 200), control("AXTextField", name, 80, 322, 400, value=p.values.get(name, "")), text("Top" if p.values.get("top") else "End", 80, 200)]

    p = Job("go on", draw, None)
    p.form_goes_on, p.form_answers = True, {"salary": "24", "website": "sam.example.com"}
    p.form_details = dict(p.form_answers)

    async def fill():
        for turn in range(1, 40):
            lines = await p._work_form(p.frame, turn)
            for line in lines.split("\n"):
                if line.startswith("scroll"):
                    p.values["top"] = "-" in line
                    p.refresh()
                elif line and not line.startswith(("answer", "done")):
                    p.do(line)
            if not lines or p._form.stage == "over":
                return lines

    said = asyncio.run(fill())
    assert p.values["Salary"] == "24" and p.values.get("Website") == ("sam.example.com" if has_website else None)
    assert ('no field here for \\"website\\"' in said or "no field here for" in said) is not has_website


@pytest.mark.parametrize(("asked", "said", "fits"), [("Employee referral name", "Jo Park and Dana Cole", False), ("Reference name", "Jo Park", True), ("Employer name", "Procter and Gamble", True), ("References", "Jo Park and Dana Cole", True)])
def test_two_people_are_no_one_name(asked, said, fits):
    assert details.plausible(asked, said) is fits


def test_a_month_that_nobody_said_is_not_typed_by_the_model():
    """22 December: "06" in a box that is called MM, under "Earliest start date"."""
    assert details.not_theirs("Earliest start date", "06", "the contact is Jo Park and Dana Cole", ME)
    assert not details.not_theirs("Earliest start date", "06", "I can start June 1", ME)
    assert not details.not_theirs("Earliest start date", "06", "put 6/1/2027 for the start", ME)
    page = [text("Earliest start date", 80, 200, 200), *({**control("AXTextField", n, 80 + 90 * i, 226, 52), "placeholder": p} for i, (n, p) in enumerate([("Month", "MM"), ("Year", "YYYY")]))]
    assert [f.asks for f in forms.read_fields(page, 1440, 900)] == ["Earliest start date | month", "Earliest start date | year"]


def test_what_was_said_of_a_name_ends_before_the_number():
    assert details.said("my preferred name is Sammy and Unit 4") == {"preferred first name": "Sammy"}
