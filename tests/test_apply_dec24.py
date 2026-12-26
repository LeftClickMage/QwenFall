"""Applying with Simplify (brain/apply.py), 24 December: Simplify fills in the page, QwenFall corrects it from the user's
file, asks for what is in neither, and sends it. The people, the companies and the pages here are made up."""

import asyncio
import json
import re
from types import SimpleNamespace

import pytest

from test_sheet_dec22 import H, W, Site, control, text

from qwenfall import commands, details
from qwenfall.brain import apply, choices, forms, sheet
from qwenfall.brain.forms import Field
from qwenfall.brain.steps import Steps

AT = "@otp.workday.com"  # where the mail of every company comes from
SAM = details.read(
    """First name: Sam
Last name: Rivers
Phone: (555) 010-7788
Location: Lakewood, NJ, USA | Lakewood, New Jersey, United States
City: Lakewood
State: New Jersey
How did you hear about us: LinkedIn | Other
Shift available: Day, Night
Need sponsorship: No
Legally authorized to work: Yes
Preferred work location: New York, NY | New York, New York
Gender: Female
Disability status: No, I do not have a disability
Previously worked here: No
Have you applied to this company before?: No
Should you require sponsorship in the future, please note below which type of sponsorship: No
Were you other than honorably discharged?: No
Send the application when everything is filled in: Yes
"""
)


@pytest.mark.parametrize(
    ("said", "is_it"),
    [("Apply to this internship with help from Simplify", True), ("use simplify to apply for this job", True), ("fill this application out with Simplify", True),
     ("apply to this one with simply fi", True), ("Apply to this internship", False), ("simplify this paragraph", False), ("what is Simplify", False),
     ("simplify the expression 2x + 4x", False), ("don't apply with simplify", False), ("open simplify", False)],
)  # fmt: skip
def test_the_words_that_start_it(said, is_it):
    assert apply.with_simplify(said) is is_it


def box(label, value="", kind="text", options=(), **kw):
    return Field(label, kind, dict(role="AXTextField", x=0, y=0, w=300, h=30), value, options=[(o, {}) for o in options], **kw)


@pytest.mark.parametrize(
    ("label", "ways", "value", "fits"),
    [("Location", ["Lakewood, NJ, USA"], "Lakewood, New Jersey, United States", True), ("Location", ["Lakewood, NJ, USA"], "Lakewood, OH, USA", False),
     ("Phone", ["(555) 010-7788"], "+1 555-010-7788", True), ("Phone", ["(555) 010-7788"], "555-010-7789", False),
     ("Phone Country", ["United States"], "\U0001f1fa\U0001f1f8 +1", True), ("Country", ["United States"], "\U0001f1fa\U0001f1f8 +1", True),
     ("LinkedIn Profile", ["https://www.linkedin.com/in/samrivers"], "linkedin.com/in/samrivers/", True), ("City", ["Lakewood"], "Springfield", False),
     ("How did you hear about us?", ["LinkedIn"], "Saw on personal LinkedIn feed", True), ("How did you hear about us?", ["LinkedIn"], "LinkedIn", True),
     ("How did you hear about us?", ["LinkedIn", "Other"], "LinkedIn employee referral", False), ("How did you hear about us?", ["LinkedIn", "Other"], "Indeed", False),
     ("How did you hear about us?", ["LinkedIn", "Other"], "Other", True)],
)  # fmt: skip
def test_what_says_the_same(label, ways, value, fits):
    kind = "text" if label in ("LinkedIn Profile", "City", "Phone") else "popup"
    assert apply.agrees(box(label, value, kind), ways) is fits


@pytest.mark.parametrize(
    ("ways", "names", "ticked"),
    [(["Day, Night"], ["Day", "Swing", "Night"], [0, 2]), (["New York, NY"], ["Greenwich, CT", "New York, NY"], [1]), (["Day and Night"], ["Day", "Night"], [0, 1]),
     (["New York, NY", "New York, New York"], ["Winston Salem, North Carolina", "New York, New York"], [1]), (["Weekend"], ["Day", "Night"], None)],
)  # fmt: skip
def test_the_boxes_to_tick(ways, names, ticked):
    assert apply.boxes_to_tick(ways, names) == ticked


@pytest.mark.parametrize(
    ("question", "answer"),
    [("Should you require sponsorship in the future, please note below which type of sponsorship (e.g. H1-B, O-1, STEM OPT, etc.)", "No"),
     ("Were you other than honorably discharged? A dishonorable discharge does not rule you out.", "No"),
     ("Voluntary Self-Identification: What is your Gender?", "Female"), ("Were you ever employed by this company?", "No"),
     ("Address (line 2)", ""), ("What is your shoe size?", "")],
)  # fmt: skip
def test_a_long_question_is_the_one_in_the_file(question, answer):
    assert details.value_for(question, SAM) == answer


@pytest.mark.parametrize(
    ("question", "company", "plain"),
    [("Have you applied to Clearwater House before?", "Clearwater House", "Have you applied to this company before?"),
     ("Were you ever employed by Northwind Studio, Inc.?", "", "Were you ever employed by this company?"),
     ("Have you worked with Python before?", "", "Have you worked with Python before?"), ("What is your GPA?", "Northwind", "What is your GPA?")],
)  # fmt: skip
def test_the_name_of_the_company_is_left_out(question, company, plain):
    assert apply.nameless(question, company) == plain


def test_a_drop_down_that_is_a_button():
    """Workday: named after its question and what is picked, with the pick as a text in it."""
    page = [text("Were you other than honorably discharged? A dishonorable discharge does not rule you out.", 183, 200, 500, 32),
            control("AXButton", "Were you other than honorably discharged? A dishonorable discharge does not rule you out. Select One Required", 183, 240, 300, 34),
            text("Select One", 191, 250, 62, 15), text("Phone", 183, 300, 50, 15), control("AXButton", "Phone Mobile", 183, 320, 300, 34), text("Mobile", 191, 330, 38, 15),
            control("AXButton", "Save and Continue", 500, 600, 145, 35), text("Save and Continue", 510, 610, 100, 15)]  # fmt: skip
    got = [(f.kind, f.label[:10], f.value) for f in forms.read_fields(page, W, H)]
    assert got == [("popup", "Were you o", ""), ("popup", "Phone", "Mobile")]


def test_what_is_chosen_stands_on_a_small_button():
    page = [text("Country Phone Code", 183, 230, 120, 15), control("AXButton", "Remove United States of America (+1)", 191, 258, 188, 20), control("AXComboBox", "Country Phone Code", 384, 258, 91, 20, value="")]
    assert forms.read_fields(page, W, H)[0].value == "United States of America (+1)"


def test_a_page_says_what_it_insists_on():
    page = [text("School", 183, 230, 120, 15), control("AXTextField", "School", 183, 250, 300, 30, value="", required=True), control("AXTextField", "Website", 183, 350, 300, 30, value="")]
    assert [f.required for f in forms.read_fields(page, W, H)] == [True, False]


def script(**left):
    b = SimpleNamespace(form_details=SAM, _log=lambda *a, **kw: None)
    s = apply.Application(b, apply.Left(**left))
    s.known = SAM
    return s


def mails(*rows):
    controls = []
    for i, (sender, subject) in enumerate(rows):
        y = 300 + 80 * i
        controls += [dict(role="AXStaticText", value=f"{sender} {subject} 1:0{i} AM Click this link to confirm your email address", x=250, y=y, w=350, h=77), text(sender, 320, y + 5, 200), text(subject, 320, y + 25, 200)]
    return apply.Page(SimpleNamespace(width=W, height=H), controls, [], apply.Panel(), "https://mail.example.com/")


CONFIRMS = r"\bverify\b.{0,40}\baccount\b"


def test_only_a_mail_of_this_company():
    """24 December: the mail of another company was opened, as "workday" is in the address of every sender."""
    import re

    s, wanted = script(company="Clearwater House"), re.compile(CONFIRMS, re.I)
    site = "https://clearwaterhouse.wd5.myworkdayjobs.com/en-US/careers/login"
    other = (f"harborlightbank{AT}", "Verify your candidate account")
    ours = (f"clearwaterhouse{AT}", "Verify your candidate account")
    assert s.newest_mail(mails(other), wanted, site) is None
    assert s.newest_mail(mails(other, ours, ours), wanted, site)["y"] == 380  # the newest of its own


@pytest.mark.parametrize(
    ("url", "right"),
    [("https://clearwaterhouse.wd5.myworkdayjobs.com/en-US/careers/activate/x1/", True), ("https://harborlightbank.wd5.myworkdayjobs.com/en-US/careers/activate/x1/", False),
     ("https://clearwaterhouse.example.com/activate/x1/", False), ("https://clearwaterhouse.wd5.myworkdayjobs.com/en-US/privacy", False),
     ("https://nam02.safelinks.protection.outlook.com/?url=https%3A%2F%2Fclearwaterhouse.wd5.myworkdayjobs.com%2Fcareers%2Factivate%2Fx1&data=1", True)],
)  # fmt: skip
def test_only_a_link_to_the_same_site(url, right):
    page = apply.Page(SimpleNamespace(width=W, height=H), [control("AXLink", url, 600, 400, 400, 20, url=url)], [], apply.Panel(), "")
    assert (script().link(page, "https://clearwaterhouse.wd5.myworkdayjobs.com/en-US/careers/login") is not None) is right


# ---------------------------------------------------------------- one application from start to end
class Job(Site):
    """A job page with a form of one page, and Simplify's column beside it."""

    known = SAM

    def __init__(self, **kw):
        super().__init__("Apply to this internship with help from Simplify", None, None)
        self.cfg = SimpleNamespace(dry_run=False, guide=False, max_turns=5, max_seconds=60.0)
        self.form_details, self.apply_on, self.apply_left = dict(self.known), True, None
        self.stage, self.list_open, self.refused, self.extra = "job", "", False, kw.get("extra", ())
        self.values = {}
        self.refresh()

    def refresh(self):
        self.draw = lambda _: self.page()
        if hasattr(self, "stage"):
            super().refresh()

    def ask(self, label, y, role="AXTextField", **kw):
        return [text(label, 100, y - 22, 300, 16), control(role, label, 100, y, 300, 30, value=self.values.get(label, ""), required=True, **kw)]

    def page(self):
        tabs = [control("AXButton", t, 1060 + 110 * i, 200, 100, 30) for i, t in enumerate(("Autofill", "Resume Score", "Profile"))]
        if self.stage == "job":
            return [text("Data Intern", 100, 120, 300, 40), control("AXButton", "Apply", 100, 200), *tabs, control("AXButton", "Start Application", 1060, 300, 300, 40)]
        if self.stage == "sent":
            return [text("Thank you for applying!", 100, 200, 400, 40), *tabs]
        out = [text("Data Intern", 100, 120, 300, 40), *self.ask("First Name", 200), *self.ask("City", 270), *self.ask("Phone", 340)]
        for i, q in enumerate(self.extra):
            out += self.ask(q, 410 + 70 * i)
        out += [control("AXButton", "Submit application", 100, 700, 200, 40)]
        if self.refused:
            out.append(text("This field is required.", 100, 740, 300, 16))
        if self.skills == "ask":
            return [*out, *tabs, text("Action Needed! Review skills", 1060, 300, 200, 20), control("AXButton", "Autofill 1 Skill", 1060, 340, 300, 40)]
        if self.filled:
            return [*out, *tabs, text("Autofill complete!", 1060, 300, 200, 20)]
        return [*out, *tabs, control("AXButton", "\u26a1 Autofill This Page", 1060, 300, 300, 40)]

    filled, skills = False, ""

    def pressed(self, hit):
        name = hit["title"]
        if name == "Apply":
            self.stage = "form"
        elif "Autofill This Page" in name:
            self.filled, self.focus = True, None
            self.values |= {"First Name": "Samuel", "City": "Springfield", "Phone": "555-010-7788"}
            self.skills = self.skills and "ask"
        elif name == "Autofill 1 Skill":
            self.skills = "done"
        elif hit["role"] == "AXTextField":
            self.focus = name
        elif name == "Submit application":
            self.refused = not all(self.values.get(q) for q in self.extra)
            self.stage = self.stage if self.refused else "sent"

    async def go(self):
        for turn in range(1, 200):
            lines = await self._work_apply(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and not line.startswith(("scroll", "press")):
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break
        return next(x for x in self.did if x.startswith("answer"))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    now = [1000.0]

    async def rest(self, seconds):
        now[0] += seconds
        await asyncio.sleep(0)

    def tick():
        now[0] += 0.01
        return now[0]

    monkeypatch.setattr(apply.Application, "rest", rest)
    monkeypatch.setattr(apply, "time", SimpleNamespace(monotonic=tick, time=tick))


def test_what_simplify_got_wrong_is_put_right_and_it_is_sent():
    p = Job()
    said = asyncio.run(p.go())
    assert p.stage == "sent" and p.apply_sent and "is sent" in said
    assert p.values == {"First Name": "Sam", "City": "Lakewood", "Phone": "555-010-7788"}  # the number was right as it was
    assert "First Name, City" in said and "Phone" not in said


def test_the_skills_that_simplify_picked_are_confirmed():
    """It waits at "Action Needed! Review skills", and fills in nothing more until its button is pressed."""
    p = Job()
    p.skills = "later"
    assert "is sent" in asyncio.run(p.go()) and p.skills == "done"


def test_what_is_in_no_file_is_asked_and_then_it_goes_on():
    p = Job(extra=("What is your shirt size?",))
    said = asyncio.run(p.go())
    assert p.stage == "form" and "shirt size" in said and list(p._form.missing) == ["What is your shirt size?"]
    left = p.apply_left
    q = Job(extra=p.extra)
    q.stage, q.filled, q.values, q.apply_left = "form", True, dict(p.values), left
    q.form_details["what is your shirt size?"] = "Medium"
    q.refresh()
    assert "is sent" in asyncio.run(q.go()) and q.values["What is your shirt size?"] == "Medium"


def test_without_the_users_line_the_last_step_is_theirs():
    p = Job()
    p.form_details.pop(details.SENDS)
    said = asyncio.run(p.go())
    assert p.stage == "form" and "is yours" in said and not p.apply_sent


def test_an_answer_is_kept_for_the_next_time(tmp_path):
    kept = details.keep(str(tmp_path), {"What is your shirt size?": "Medium"})
    file = next(tmp_path.glob("*.txt"))
    assert kept and "What is your shirt size?: Medium" in file.read_text() and file.stat().st_mode & 0o077 == 0
    assert details.value_for("What is your shirt size?", details.read(file.read_text())) == "Medium"
    assert json.dumps(kept)


def test_the_second_time_at_a_company_it_says_so(tmp_path):
    details.note_application(str(tmp_path), "Data Intern", "Clearwater House, Inc.", "https://clearwater.example.com/apply?x=1")
    assert details.applied_to(str(tmp_path)) == {"clearwaterhouse"}
    assert (tmp_path / details.APPLIED).stat().st_mode & 0o077 == 0 and "x=1" not in (tmp_path / details.APPLIED).read_text()
    s = script(company="Clearwater House")
    asks = box("Have you applied to Clearwater House before?", kind="popup")
    assert s.ways(asks) == []  # their "No" was said about other companies
    s.b.applied = details.applied_to(str(tmp_path))
    assert s.ways(asks) == ["Yes"]


def test_a_new_mail_is_waited_for_after_it_was_sent_again():
    import re

    s, wanted = script(company="Clearwater House", mails=1), re.compile(CONFIRMS, re.I)
    ours = (f"clearwaterhouse{AT}", "Verify your candidate account")
    assert s.newest_mail(mails(ours), wanted, "https://clearwaterhouse.wd5.myworkdayjobs.com/") is None  # the one whose link had expired
    assert s.newest_mail(mails(ours, ours), wanted, "https://clearwaterhouse.wd5.myworkdayjobs.com/")["y"] == 300


SHIRT, TEAM = "What is your T-shirt size?", "Which team interests you most?"


@pytest.mark.parametrize(
    ("said", "sizes", "got"),
    [("medium, and platform", ["XS", "S", "M", "L"], {SHIRT.lower(): "Medium", TEAM.lower(): "Platform"}), ("extra small; product", ["XS", "S", "M", "L"], {SHIRT.lower(): "Extra small", TEAM.lower(): "Product"}),
     ("I wear a large", ["Small", "Medium", "Large"], {SHIRT.lower(): "Large"})],
)  # fmt: skip
def test_a_size_said_in_words(said, sizes, got):
    assert details.replies(said, {SHIRT: sizes, TEAM: ["Product", "Platform"]}, [SHIRT, TEAM]) == got
    assert forms.other_words("Medium", SHIRT) == ["M"] and forms.other_words("Medium", "Medium of your work") == []


@pytest.mark.parametrize(
    ("question", "answer"),
    [("Do you hold U.S. citizenship?", "Yes"), ("Are you not a U.S. citizen?", ""), ("Are you a U.S. citizen or permanent resident?", ""), ("Years of relevant experience", "1-3"),
     ("How many years of experience do you have with Python?", ""), ("Does anyone in your family, or a friend, work at Clearwater House?", "No"), ("Who in your family works here?", ""),
     ("Have you ever submitted an application to Clearwater House?", "No"), ("Are you able to work onsite as described in the job posting?", "Yes"), ("Are you able to work onsite in Dallas, TX?", "")],
)  # fmt: skip
def test_the_same_question_in_other_words(question, answer):
    known = details.read(
        "Are you a U.S. citizen?: Yes\nHow many years of experience do you have in the position you are applying for?: 1-3\nDo you have friends or relatives employed by this company?: No\n"
        "Have you applied to this company before?: No\nCan you meet the onsite requirements as detailed in the job posting?: Yes"
    )
    if "permanent" in question:
        known["are you a u.s. citizen?"] = "No"  # which says nothing about a permanent resident
    assert (details.value_for(question, known) or details.value_for(apply.nameless(question, "Clearwater House"), known)) == answer


def test_who_referred_them_is_not_asked_when_nobody_did():
    known = details.read('If "Employee Referral" was selected, please type the full name of the referring employee: N/A')
    asks = 'If "Employee Referral" was selected for "How did you first learn about this opening?" please type the full name of the referring employee. If not, please type in "N/A"'
    assert details.value_for(asks, known) == "N/A" and details.value_for("Phone number of the person who referred you", known) == ""


def test_a_description_that_says_thanks_is_no_confirmation():
    s = script()
    s.b._usable = None
    frame = SimpleNamespace(width=W, height=H)
    thanks = text("Thank you for your interest in joining Northwind.", 100, 300, 500)
    page = apply.Page(frame, [thanks, control("AXButton", "Apply", 100, 200)], [], apply.Panel(), "")
    assert s.kind_of(page) == "job"
    s.pages = 1
    assert s.kind_of(apply.Page(frame, [text("Thank you for applying!", 100, 300, 500)], [], apply.Panel(), "")) == "sent"


@pytest.mark.parametrize(("line", "may"), [
    ("Unread Workday Verify your candidate account 9:41 AM Click this link to confirm your email address", True),
    (f"Unread noreply{AT} Verify your candidate account 9:41 AM Click this link to confirm", True),
    (f"Unread harborlightbank{AT} Verify your candidate account 9:41 AM Click this link", False),  # another company
    ("Workday Verify your candidate account 9:41 AM Click this link to confirm your email address", False),  # read already
    ("Unread Workday Verify your candidate account Mon 12/21 Click this link to confirm your email address", False),  # not of today
])
def test_a_mail_that_names_no_company(line, may):
    assert apply.Application.nobodys(line) is may


def test_a_long_answer_is_known_again_by_its_beginning():
    """The client tells the first 120 letters of a box: an essay that stood there was "not changed" and asked about."""
    essay = "I made a small timer for my robotics club. " * 8
    assert apply.agrees(box("Tell us about one thing you built", essay[:120]), [essay.strip()])
    assert not apply.agrees(box("Tell us about one thing you built", "I made something else. " * 6), [essay.strip()])


def test_a_notice_is_agreed_to_when_the_user_said_so_once():
    """"May I, here and in later applications?" is asked for the first one, and kept under one name for all."""
    p = Job(extra=("I acknowledge that I have read the Candidate Privacy Notice",))
    said = asyncio.run(p.go())
    assert p.stage == "form" and "Agree to privacy notices" in said and list(p._form.missing) == [details.CONSENT_ASKED]
    q = Job(extra=p.extra)
    q.form_details[details.CONSENT] = "Yes"
    assert "is sent" in asyncio.run(q.go()) and q.values[p.extra[0]] == "Yes"


@pytest.mark.parametrize(("slug", "title", "texts", "name"), [
    ("greenhouse", "Job Application for AI - Summer 2027 Intern at Lumen Capital", [], "Lumen Capital"),
    ("lumencapital", "AI Intern", ["Back to jobs", "Lumen Capital is a leader in investments"], "Lumen Capital"),
    ("northwind", "Northwind - Software Engineer Intern", [], "Northwind"),
    ("clearwater-house", "Data Intern", ["nothing here"], "clearwater house"),
    ("beaconstudio", "Software Engineer Intern @ Beacon Studio", [], "Beacon Studio"),
])  # fmt: skip
def test_the_name_of_the_company_is_the_one_on_the_page(slug, title, texts, name):
    """"Have you worked for Lumen Capital?" was asked, as the address says "lumencapital"."""
    assert apply.company_of(slug, title, texts) == name


def test_a_long_question_is_shown_by_what_it_asks():
    legal = "We are seeking the below information for the exclusive and limited purpose of complying with export control laws. We will not use it for any other purpose. "
    assert apply.in_short(legal * 2 + "Are you a citizen or legal permanent resident of Cuba or Iran?") == "Are you a citizen or legal permanent resident of Cuba or Iran?"
    assert len(apply.in_short(legal * 3)) < 200 and apply.in_short("What is your T-shirt size?") == "What is your T-shirt size?"


def test_a_place_is_found_in_a_list_of_states():
    """"US - New Jersey" was not found under "Current Location": the letters typed were those of the town."""
    f, ways = forms.Field(label="Current Location", kind="popup", value="", el={}), ["Lakewood, NJ, USA", "Lakewood, New Jersey, United States"]
    f.known = {"country": "United States", "state": "New Jersey"}
    assert apply.state_names(ways) == ["New Jersey"]
    for names, hit in (
        (["Canada - Ontario", "US - New Hampshire", "US - New Jersey", "US - New York"], 2),
        (["US - New Hampshire"], None),
        (["New York", "New Jersey"], 1),
        (["Lakewood, Ohio, United States", "Lakewood, New Jersey, United States"], 1),
        (["Lakewood, OH"], None),
        (["United Kingdom", "United States"], 1),
        (["United Kingdom", "United States (US)"], 1),
    ):
        assert apply.pick(f, ways, names) == hit, names
    for value, right in (("US - New Jersey", True), ("United States", True), ("US - New York", False), ("Lakewood, OH", False)):
        f.value = value
        assert apply.agrees(f, ways) is right, value


def test_the_name_they_go_by_and_full_time_in_a_summer():
    for q in ("Chosen Name", "What name do you go by?", "What should we call you?", "What would you like to be called?"):
        assert details.kind_of(q) == "preferred first name", q
    assert details.kind_of("May we call you at work?") == details.kind_of("How can we call you back?") == ""
    assert details.topic_of("Are you available to work full-time for 12 weeks in Summer 2027?") == "full time"
    assert details.topic_of("Can you work full-time in 2028?") == ""


def test_more_questions_that_the_file_answers():
    known = {"state": "New Jersey", "country": "United States", "school": "Northfield State University", "degree": "Bachelor's Degree | BS", "preferred first name": "Sam", "authorized": "Yes", "sponsorship": "No"}
    for q, a in (
        ("Do you live in New York or California?", "No"),
        ("Are you currently based in New Jersey, New York or Connecticut?", "Yes"),
        ("Do you live in New York, Chicago or London?", ""),
        ("Are you based in New York or willing to relocate?", ""),
        ("Which University do/did you attend?", "Northfield State University"),
        ("Which high school did you attend?", ""),
        ("What education level are you currently pursuing?", "Bachelor's Degree | BS"),
        ("What is the highest education level of your parents?", ""),
        ("Do you have a preferred name, other than the name indicated above? If yes, please indicate that name below.", "Sam"),
        ("If hired, are you legally authorized to work for any employer in the United States?", "Yes"),
        ("If hired, are you legally authorized to work for any employer in Canada?", ""),
    ):
        assert details.value_for(q, known) == a, q
    assert details.value_for("Are you authorized to work for any employer in the United States?", {**known, "sponsorship": "Yes"}) == ""


def test_only_the_part_of_a_date_that_is_asked_for():
    """"May 2029" was typed into a list of months."""
    known = {"graduation date": "May 2029"}
    for q, a in (("What is your expected graduation month?", "05"), ("When is your anticipated Graduation Month?", "05"), ("What is your expected graduation year?", "2029"), ("What is your expected graduation date?", "May 2029")):
        assert details.value_for(q, known) == a, q
    f = forms.Field(label="What is your expected graduation month?", kind="popup", value="", el={})
    assert "May" in apply.every_way(f, ["05"])


@pytest.mark.parametrize(("question", "before", "out"), [
    ("If yes, can you please indicate the last month you worked for Lumen Capital", "No", True),
    ("If you answered “Yes,” please list the U.S. government entity you worked for.", "No, I have never.", True),
    ("If you answered “Yes,” please list the U.S. government entity you worked for.", "Yes, I do work/have worked for a U.S. government entity.", False),
    ("If so, when?", "I have not worked there", True),
    ("If no, please explain", "Yes", True),
    ("If no, please explain", "No", False),
    ("If you selected 'Other', please list your University:", "Northfield State University", True),
    ("If other, please specify", "Other", False),
    ("If yes, when?", "", False),
    ("If hired, can you work nights?", "No", False),
    ("What is your name?", "No", False),
])  # fmt: skip
def test_what_follows_a_no_drops_out(question, before, out):
    assert apply.drops_out(question, before) is out


def test_the_office_is_found_in_a_question_that_names_the_company():
    app = script(company="Lumen Capital")
    app.known = {"preferred work location": "New York"}
    names = ["Greenwich, CT", "New York, NY", "Stamford, CT"]
    f = Field(label="Lumen Capital is an office-first culture. Please review the job description to identify the office.", kind="checks", value="", el={}, options=[(n, {}) for n in names])
    assert app.ways(f) == ["New York"]


def test_the_question_after_half_a_page_of_law():
    known = {"authorized": "Yes", "sponsorship": "No", "country": "United States"}
    law = "We will sponsor any qualified candidate for US work authorization if we are legally able; including TN, E-3, and more. In compliance with federal law, all persons hired will be required to verify identity and eligibility to work in the United States upon hire. Please respond to the questions below: "
    assert details.value_for(law + "If hired, are you legally authorized to work for any employer in the United States?", known) == "Yes"
    assert details.value_for(law + "Will you now or in the future require sponsorship?", known) == "No"
    assert details.value_for(law + "Why do you want to work here?", known) == ""
    assert details.value_for(law.replace("eligibility to work in the United States", "eligibility to work in Canada") + "Are you legally authorized to work?", known) == ""


def test_a_name_in_curly_quotes_can_be_clicked():
    """24 December: the click on "If you answered “Yes,” ..." was refused, and the answer typed into whatever had the focus."""
    me = SimpleNamespace(_fresh_step=lambda: None, _placed=False)
    for name in ("If you answered “Yes,” please list", "“Yes”", 'He said "no" and “yes”', "it’s"):
        line = Steps._click(me, 100, 200, SimpleNamespace(width=1000, height=1000), name)
        got = commands.parse_line(line)
        assert got.args["x"] == 100 and got.args["name"] == re.sub("[“”\"’]", "'", name), line


def test_whether_they_graduate_in_that_time():
    for q, when, a in (
        ("Will you graduate from January 2028-Summer 2028?", "May 2029", "No"),
        ("Will you graduate from January 2028-Summer 2028?", "May 2028", "Yes"),
        ("Are you currently enrolled in an undergraduate degree program with an expected graduation date between July and December 2028?", "May 2029", "No"),
        ("Will you graduate between December 2028 and June 2029?", "May 2029", "Yes"),
        ("Are you graduating between Fall 2028 and Spring 2029?", "May 2029", "Yes"),
        ("Will you graduate between 2028 and 2030?", "May 2029", "Yes"),
        ("Will you graduate between Winter 2028 and Spring 2029?", "May 2029", ""),
        ("Will you complete a Master's degree and graduate between 2028 and 2030?", "May 2029", ""),
        ("Will you graduate between December 2028 and June 2029?", "2029", ""),
    ):
        assert details.value_for(q, {"graduation date": when, "school": "Northfield State University"}) == a, (q, when)
    assert details.kind_of("What is your home Zip Code?") == "zip code"


def test_a_yes_about_one_company_is_not_said_to_the_next():
    q = "Do you know anyone who works at Lumen Capital?"
    assert apply.file_key(q, "Lumen Capital", "Yes") == f"{q} (Lumen Capital)"
    assert apply.file_key(q, "Lumen Capital", "No") == "Do you know anyone who works at this company?"
    assert apply.file_key("What is your T-shirt size?", "Lumen Capital", "Medium") == "What is your T-shirt size?"
    app = script(company="Lumen Capital")
    app.known = {details.clean_label(f"{q} (Lumen Capital)").lower(): "Yes", "do you know anyone who works at this company?": "No"}
    assert app.ways(Field(label=q, kind="popup", value="", el={})) == ["Yes"]
    app.left.company = "Beacon Studio"
    assert app.ways(Field(label=q.replace("Lumen Capital", "Beacon Studio"), kind="popup", value="", el={})) == ["No"]


def test_a_why_is_found_again_when_the_company_is_not_known():
    q = "Why do you want to work here?"
    app = script()
    app.known = {details.clean_label(apply.file_key(q, "", "Because I like games")).lower(): "Because I like games"}
    assert app.ways(Field(label=q, kind="text", value="", el={})) == ["Because I like games"]


def test_what_is_asked_after_a_sentence_about_the_role():
    e = "This role applies only to students currently enrolled in a school or education program. Are you currently enrolled in a school or education program?"
    assert details.topic_of(e) == "enrolled"
    q = "your country of residence from the list below. Lumen Capital typically requires employees to work and reside in the country of their employment."
    f = forms.Field(label=q, kind="popup", value="", el={})
    assert apply.pick(f, ["United States of America"], ["Canada", "United Kingdom", "USA"]) == 2
    assert "USA" in apply.every_way(f, ["United States of America"])


def test_the_month_they_start_and_the_visa_of_a_citizen():
    known = {"start date": "June 1, 2027", "are you a u.s. citizen?": "Yes"}
    assert details.value_for("Please select the month you will be able to start your internship.", known) == "06"
    assert "June" in forms.other_words("06", "Please select the month you will be able to start your internship.")
    assert details.value_for("What month did you start your current job?", known) == ""
    assert details.value_for("What is your current visa status?", known).startswith("U.S. citizen")
    assert details.value_for("What is your current visa status?", {"start date": "June 1, 2027"}) == ""


def test_other_stays_when_it_was_the_answer():
    """24 December: "Other" was picked for May 2029 among December 2027 and Summer 2028, and called wrong at the next look."""
    app, ways = script(), ["May 2029"]
    other = Field(label="What is your anticipated graduation month and year?", kind="popup", value="Other", el={})
    assert apply.pick(other, ways, ["December 2027", "Spring/Summer 2028", "Other"]) == 2
    assert not app.is_right(other, ways)  # that is how Simplify may have left it
    app.taken[app.key(other), ways[0]] = "Other"
    assert app.is_right(other, ways) and not app.is_right(other, ["December 2027"])


class LongList:
    """40 languages, each with its box, on a page of which 10 lines show; after them comes the next question."""

    names = [*(f"Language {i}" for i in range(12)), "English", *(f"Language {i}" for i in range(12, 40)), "German", "Spanish", "Other"]

    def __init__(self, app):
        self.app, self.on, self.at = app, set(), 0
        app.read, app.scroll, app.click, app.rest = self.read, self.scroll, self.click, self.rest
        app.frame = lambda: SimpleNamespace(width=W, height=H)
        app.b = SimpleNamespace(_seen=lambda _: (60, H - 10), _stride=lambda n: n, _log=lambda *a, **k: None, form_skips=False)

    def boxes(self):
        lines = [(n, 100 + 60 * i) for i, n in enumerate(self.names)] + [(n, 100 + 60 * len(self.names) + 200 + 60 * i) for i, n in enumerate(("Welsh", "None"))]
        return [control("AXCheckBox", n, 100, y - self.at, 20, 20, value="1" if n in self.on else "0") for n, y in lines if 60 < y - self.at < H - 30]

    async def read(self):
        return apply.Page(SimpleNamespace(width=W, height=H), self.boxes(), [], apply.Panel(), "")

    async def scroll(self, dy):
        self.at += dy
        return self.at < 60 * len(self.names)

    async def click(self, el, name="", *more):
        self.on ^= {name}

    async def rest(self, s):
        pass


@pytest.mark.parametrize(("answer", "ticked"), [("German", {"German"}), ("English, Spanish", {"English", "Spanish"}), ("Spanish and German", {"Spanish", "German"}), ("Welsh", set())])
def test_a_box_further_down_a_long_list(answer, ticked):
    app = script()
    page = LongList(app)
    f = Field(label="Please select all the languages you speak fluently.", kind="checks", value="", el=page.boxes()[0], options=[(b["title"], b) for b in page.boxes()], required=True)
    assert app.goes_on(f)
    assert asyncio.run(app.tick_all(f, [answer], None)) is bool(ticked)
    assert page.on == ticked
    app.still_open(f, "")
    assert app.open[f.name][1] == []  # ten of forty are not read out as if they were all


def test_two_answers_are_not_the_first_of_them():
    assert apply.boxes_to_tick(["English, Spanish"], ["English", "French"]) is None
    assert apply.boxes_to_tick(["English, Spanish"], ["English", "Spanish"]) == [0, 1]
    assert apply.boxes_to_tick(["English"], ["English", "French"]) == [0]




def test_a_school_that_is_not_in_the_list():
    for q in ('Which university are you currently attending? Select "Other" if not listed', "If your school is not listed, please choose “Other”", "Pick other if you don't see it"):
        assert apply._ELSE_OTHER.search(q), q
    for q in ("Is there any other context you'd like to share?", "Other links", "Which other locations are not of interest?"):
        assert not apply._ELSE_OTHER.search(q), q
    app = script()
    app.lead = "school", "Which university?", "Other"
    app.taken = {("school", "Harborview State University - Lakeside"): "Other"}
    page = SimpleNamespace(fields=[])
    for q in ('If your school selection was "Other" please write your school name here.', "If you selected 'Other', please list your University:", "If other, please specify"):
        assert app.follow_up(box(q), page, []) == ["Harborview State University - Lakeside"], q
        app.lead = "school", "Which university?", "Rice"
        assert app.follow_up(box(q), page, []) == ["N/A"], q
        app.lead = "school", "Which university?", "Other"
    app.taken = {}
    assert app.follow_up(box("If other, please specify"), page, []) is None  # theirs to say
    assert app.follow_up(box("If you selected a response other than “none of the above,” please list it"), page, []) is None


@pytest.mark.parametrize("makes", [True, False])
def test_the_account_button_below_the_fold(makes):
    """24 December, a window 760 pixels high: "Create Account" was out of sight, and it gave up after 9 seconds."""
    app, at, pressed = script(), [0], []
    app.b = SimpleNamespace(_seen=lambda _: (60, 700), _stride=lambda n: n, _log=lambda *a, **k: None, form_skips=False, form_details=SAM)
    app.known = SAM
    name = "Create Account" if makes else "Sign In"

    async def read():
        rows = [control("AXButton", "Sign In", 900, 80, 60, 20), text("Password", 100, 500 - at[0]), control("AXButton", name, 100, 900 - at[0], 200, 40)]
        panel = apply.Panel([control("AXButton", "\u26a1 Create Account & Autofill" if makes else "\u26a1 Sign In & Autofill", 1100, 300, 300, 40), text("Autofill complete!", 1100, 200)])
        return apply.Page(SimpleNamespace(width=W, height=760), [r for r in rows if 0 < r["y"] < 740], [], panel, "https://a.example.com/")

    async def scroll(dy):
        at[0] += dy
        return at[0] < 900

    async def click(el, name="", *more):
        pressed.append((el["title"], el["y"] + at[0]))

    async def rest(_s):
        pass

    async def until(test, seconds, every=0.5):
        page = await read()
        return test(page), page

    app.read, app.scroll, app.click, app.rest, app.until = read, scroll, click, rest, until
    asyncio.run(app.account(asyncio.run(read())))
    assert pressed[-1] == (name, 900) and len(pressed) == 2


def test_where_they_live_in_many_words():
    known = {"city": "Lakewood", "state": "New Jersey", "location": "Lakewood, NJ, USA", "country": "United States of America"}
    for q, a in (
        ("What is your current located city?", "Lakewood"), ("Current city", "Lakewood"), ("In which city are you located?", "Lakewood"), ("City of residence", "Lakewood"),
        ("What is your home town?", ""), ("What city were you born in?", ""), ("Which city would you like to work in?", ""), ("What city is your school in?", ""),
        ("Current city and state", "Lakewood, NJ, USA"), ("City, State", "Lakewood, NJ, USA"), ("Current state", "New Jersey"),
        ("Are you located in the United States?", "Yes"), ("Do you currently reside in the U.S.?", "Yes"), ("Are you currently located in California?", "No"), ("Are you based in Canada?", "No"),
    ):  # fmt: skip
        assert details.value_for(q, known) == a, q


def test_what_ashby_showed():
    known = {"sponsorship": "No", "authorized": "Yes", "ethnicity": "Asian", "website": "https://samrivers.example.com/", "how heard": "LinkedIn"}
    for q, a in (
        ("Requesting visa sponsorship? *", "No"), ("Is visa sponsorship required?", "No"), ("Do you need a visa to work in the US?", "No"), ("Immigration sponsorship", "No"), ("Seeking visa sponsorship", "No"),
        ("Can you legally work in the US?", "Yes"), ("Do you have US work rights?", "Yes"), ("What type of visa sponsorship do you need?", ""), ("Are you authorized to work in Canada?", ""),
        ("Which ethnicity(ies) do you identify with? Please select all that apply.", "Asian"), ("GitHub or personal website*", known["website"]), ("Portfolio / GitHub", known["website"]),
        ("Please share a link to your portfolio", known["website"]), ("Github Link", ""), ("Portfolio password", ""), ("LinkedIn or GitHub", ""), ("Company website", ""),
    ):  # fmt: skip
        assert details.value_for(q, known) == a, q
    assert details.against_the_file("Would a visa be asked of us for you?", "Yes", known) and not details.against_the_file("Would a visa be asked of us for you?", "No", known)
    assert details.against_the_file("Is it legally possible for you to work with us?", "No", known) and not details.against_the_file("Which visa do you hold?", "F-1", known)
    assert not details.against_the_file("Can you work without sponsorship?", "Yes", known)
    assert details.whole_date("May 15, 2029") == "05/15/2029" and details.whole_date("May 2029") == ""


def test_boxes_that_say_it_in_other_words():
    app = script()
    app.known, app.b = SAM, SimpleNamespace(_seen=lambda _: (60, 900), form_skips=False, _log=lambda *a, **k: None)
    app.frame = lambda: SimpleNamespace(width=W, height=900)
    on = set()

    def there(names):
        return [(n, control("AXCheckBox", n, 100, 200 + 30 * i, 20, 20, value="1" if n in on else "0")) for i, n in enumerate(names)]

    for q, ways, names, want in (
        ("Degree Type", ["Bachelor's Degree", "BS"], ["Undergraduate/Bachelors", "Master's", "PhD", "MBA"], "Undergraduate/Bachelors"),
        ("Which ethnicity(ies) do you identify with?", ["Asian"], ["Asian or Asian American", "Black or African American", "White"], "Asian or Asian American"),
        ("Where would you like to be based?", ["New York, NY"], ["SF office", "NYC office"], "NYC office"),
    ):
        on.clear()
        f = Field(q, "checks", {}, "", options=there(names))

        async def click(el, name="", *more):
            on.add(name)

        async def again(f, seconds=1.5, test=None, q=q, names=names):
            return Field(q, "checks", {}, "", options=there(names))

        app.click, app.again = click, again
        assert asyncio.run(app.tick_all(f, ways, None)) and on == {want}, q


def test_a_date_goes_in_and_its_calendar_is_closed():
    """24 December, Ashby: the calendar at the box is a dialog; while it was open, the form had no fields."""
    app, did = script(), []
    app.b.form_skips = False
    q = "What is your graduation date?"

    async def click(el, name="", *more):
        did.extend(more)

    async def again(f, seconds=1.5, test=None):
        return Field(q, "text", {}, "05/15/2029")

    app.click, app.again = click, again
    f = Field(q, "text", {}, "", hint="Pick date...")
    assert asyncio.run(app.write(f, ["May 15, 2029"], SimpleNamespace(controls=[])))
    assert did == ['type "05/15/2029"', "press tab"]
    assert app.is_right(Field(q, "text", {}, "05/15/2029"), ["May 15, 2029"])
    did.clear()
    asyncio.run(app.write(Field("GPA", "text", {}, ""), ["3.8"], SimpleNamespace(controls=[])))
    assert did == ['type "3.8"']


def test_boxes_whose_question_is_out_of_sight():
    """24 December: 39 languages; the boxes on the second screen were asked for one by one ("64 questions")."""
    q = "Please select all the languages you speak fluently."

    def boxes(names, y, **kw):
        return [x for i, n in enumerate(names) for x in (control("AXCheckBox", n, 100, y + 24 * i, 14, 14, value="0", **kw), text(n, 125, y + 24 * i, 80, 16))]

    first = [text(q, 100, 200, 300, 16), *boxes(("Arabic", "Czech", "Danish"), 230, group=q, required=True)]
    f = apply.grouped(forms.read_fields(first, W, H), first)
    assert [(x.kind, x.required, len(x.options)) for x in f] == [("checks", True, 3)]
    second = [*boxes(("Dutch", "English"), 150, group=q, required=True), text("Which programming languages do you know?", 100, 230, 300, 16), *boxes(("Python", "Java"), 260, group="Which programming languages do you know?", required=True)]
    g = apply.grouped(forms.read_fields(second, W, H), second)
    assert [(details.clean_label(x.label), len(x.options)) for x in g] == [(details.clean_label(q), 2), ("Which programming languages do you know?", 2)]
    app = script()
    app.seen = {app.key(f[0])}
    assert app.met(g[0]) and g[0].hint == apply._BELOW and not app.met(g[1])
    alone = boxes(("Welsh",), 150, group=q, required=True)
    assert [x.kind for x in apply.grouped(forms.read_fields(alone, W, H), alone)] == ["checks"]
    under_the_bar = [text(q, 100, 30, 300, 16), *boxes(("Dutch", "English", "French"), 52, group=q, required=True)]
    h = apply.grouped(forms.read_fields(under_the_bar, W, H), under_the_bar)
    assert [(x.kind, x.hint) for x in h] == [("checks", apply._BELOW)] and len(h[0].options) < 3
    consent = [text("Privacy", 100, 200, 300, 16), *boxes(("I agree to the privacy policy",), 230, group="Privacy", required=True)]
    assert [x.kind for x in apply.grouped(forms.read_fields(consent, W, H), consent)] == ["check"]


def test_a_radio_question_that_is_out_of_sight():
    row = [control("AXRadioButton", n, 100, 150 + 30 * i, 14, 14, value="0", group="Which visa do you hold?", required=True) for i, n in enumerate(("OPT", "TN", "None"))]
    f = forms.read_fields(row, W, H)
    assert [(x.kind, x.label, x.required) for x in f] == [("radio", "Which visa do you hold?", True)]


def test_a_list_is_read_to_its_end():
    """Seven years, five of them in sight; at the end of the list the wheel moves the page under it."""
    years = ["Before 2021", "2021", "2022", "2023", "2024", "2025", "2026"]
    app, page, moved = script(), {"list": 0, "page": 0}, []

    def controls():
        rows = [text(n, 120, 300 + 31 * i - page["page"], 200, 17) for i, n in enumerate(years[page["list"] : page["list"] + 5])]
        return [text("Select your test score", 100, 60 - page["page"], 300, 16), *rows, text("What is your GPA?", 100, 700 - page["page"], 200, 16)]

    async def do(*lines):
        dy = int(lines[0].split()[-1])
        step = min(2 - page["list"], round(dy / 31))
        page["list"] += step
        page["page"] += dy if not step else 0
        moved.append(dy)

    async def read():
        return SimpleNamespace(controls=controls())

    async def rest(_s):
        pass

    app.do, app.read, app.rest, app.frame = do, read, rest, lambda: SimpleNamespace(width=W, height=H)
    first = [c for c in controls() if c["x"] == 120]
    assert asyncio.run(app.to_its_end(None, first)) == years
    assert len(moved) == 2


def test_the_questions_behind_a_list_are_not_its_choices():
    """The page was moved up to show the whole list, and the next questions came into sight with it."""
    q, years = "When did you graduate from High School?", ["Before 2021", "2021", "2022", "2023", "2024", "2025", "2026"]
    app = script()
    was, now = control("AXComboBox", q, 134, 413, 442, 21), control("AXComboBox", q, 134, 134, 442, 21)
    f = forms.Field(q, "popup", was)
    lines = [text(n, 120, 164 + 31 * i, 521, 31, ancestor=q) for i, n in enumerate(years)]
    page = [text(n, 134, y, 192, 15, ancestor="Job Application") for n, y in (("Provide your best result on ACT:", 317), ("When is your graduation date?", 384))]

    async def read():
        return SimpleNamespace(controls=[now, *lines, *page], frame=SimpleNamespace(width=W, height=H))

    async def rest(_s):
        pass

    app.read, app.rest = read, rest
    _, shown = asyncio.run(app.lines(f, [apply._NONE], [was], 0.0))
    assert app.choices(app.of_the_list(f, shown)) == years
    assert app.choices(app.of_the_list(forms.Field("Another", "popup", now), shown)) == years


def test_a_heading_one_pixel_beside_the_list():
    """A list over boxes to tick: their heading is one pixel beside the lines, and "May" among them would be ticked for the month."""
    q, months = "When would you be able to start?", ["April", "May", "June", "July", "August", "September", "October"]
    app, box = script(), control("AXComboBox", "When would you be able to start?", 134, 134, 442, 21)
    f = forms.Field(q, "popup", box)
    lines = [text(n, 120, 164 + 31 * i, 521, 31, ancestor=q) for i, n in enumerate(months)]
    page = [text(n, x, y, w, 15, ancestor="All the languages") for n, x, y, w in (("All the languages", 119, 340, 301), ("Arabic", 140, 360, 40), ("Dutch", 140, 382, 38))]

    async def read():
        return SimpleNamespace(controls=[box, *lines, *page], frame=SimpleNamespace(width=W, height=H))

    async def rest(_s):
        pass

    app.read, app.rest = read, rest
    _, shown = asyncio.run(app.lines(f, [apply._NONE], [box], 0.0))
    assert app.choices(app.of_the_list(f, shown)) == months
    assert asyncio.run(app.lines(f, ["Dutch"], [box], 0.0))[0] is None
    assert app.choices(app.goes_with(months[:3], 120, [*lines, *page])) == months
    assert app.owned(box, [text("This is required", 134, 160, 100, 15, ancestor=q)]) == []


def test_what_there_is_when_the_answer_is_not_among_it():
    """"06/01/2027" is not one of its choices: which are, by voice, nobody knew."""
    app, q = script(), "When are you available to start?"
    f = forms.Field(q, "popup", control("AXComboBox", q, 134, 134, 442, 21), required=True)
    app.b.form_skips = False
    dates, looked = ["February 8 - August 6", "February 22 - August 20"], []
    app.ways = lambda _f: ["06/01/2027"]

    async def no(*_a):
        return False

    async def nothing(*_a, **_k):
        return None

    async def offers(field, _page):
        looked.append(1)
        app.offered[field.name] = dates
        return dates

    app.choose, app.back_to, app.again, app.read, app.offers = no, nothing, nothing, nothing, offers
    for _ in range(3):
        asyncio.run(app.one_field(f, SimpleNamespace(controls=[], fields=[f])))
    assert app.open[f.name] == ('"06/01/2027" is not one of its choices', dates, True) and len(looked) == 1


def test_the_words_on_a_pinned_tab_are_no_question():
    """Zen's hidden sidebar lies over the left of the page: a pinned tab stood right above the boxes for the offices."""
    q = "Please select the office(s) you can work in"
    tab = control("AXRadioButton", "Sign In", 13, 797, 189, 35, value="0")
    on_it = [text("Sign In", 45, 805, 38, 14, ancestor="Sign In"), text("Back to pinned url", 45, 822, 76, 10, ancestor="Sign In")]
    offices = [control("AXCheckBox", n, 119, 852 + 22 * i, 14, 14, value="0", group=q) for i, n in enumerate(("Greenwich, CT", "New York, NY", "Stamford, CT"))]
    page = text("Sign In", 462, 393, 56, 21, ancestor="Sign In")
    left = sheet.without_tabs([tab, *on_it, *offices, page])
    assert left == [*offices, page]
    assert [(f.label, f.kind) for f in apply.grouped(forms.read_fields(left, W, H), left)] == [(q, "checks")]


def test_a_list_waits_until_the_page_has_stopped_taking_the_wheel():
    app, waited = script(), []

    async def rest(s):
        waited.append(s)

    app.rest = rest
    asyncio.run(app.wheel_is_free())
    assert not waited
    app.page_turned = apply.time.monotonic()
    asyncio.run(app.wheel_is_free())
    assert 1.4 < waited[0] <= 1.6


def test_the_wheel_goes_as_far_as_the_script_says():
    """A small model's `scroll` is made a big one in the middle of the screen. A list at the foot of the window, measured by code, was missed by it."""
    from qwenfall.brain.loop import Brain

    at_the_foot, frame = commands.parse_line("scroll 242 917 0 71", width=1000, height=1000), SimpleNamespace(width=1000, height=1000)
    b = SimpleNamespace(provider=SimpleNamespace(brief=True), _script=object(), _measured=False, _hunt=None)
    assert Brain._over_the_page(b, at_the_foot, frame) is at_the_foot
    b._script = None
    assert Brain._over_the_page(b, at_the_foot, frame).args["dy"] > 500


@pytest.mark.parametrize("worth", [0.35, 1.0, 1.4])
def test_the_page_goes_where_it_should_whatever_a_line_of_the_wheel_is_worth(worth):
    app, page = script(), {"y": 850}

    async def do(line):
        page["y"] -= round(int(line.split()[-1]) * worth)

    async def again(f, _s):
        return forms.Field("Country", "popup", control("AXComboBox", "Country", 134, page["y"], 442, 21))

    async def rest(_s):
        pass

    app.do, app.again, app.rest, app.frame = do, again, rest, lambda: SimpleNamespace(width=W, height=H)
    asyncio.run(app.move_page(asyncio.run(again(None, 0)), 550))
    assert abs(page["y"] - 300) < 60


@pytest.mark.parametrize("worth", [0.44, 1.0])
def test_a_long_list_is_turned_without_passing_over_a_line(worth):
    names, app, at = [f"Country {i:03}" for i in range(198)], script(), {"list": 0.0}
    turns, seen = [], set(names[:9])  # the first screen was read before

    def shown():
        rows = [(n, 300 + 31 * i - round(at["list"])) for i, n in enumerate(names)]
        return [text(n, 120, y, 521, 31) for n, y in rows if 290 <= y < 560]

    async def do(line):
        turns.append(line)
        at["list"] = max(0.0, min(31 * 198 - 270, at["list"] + int(line.split()[-1]) * worth))

    async def lines(_f, ways, _before, _s):
        now = shown()
        seen.update(name for el in now if (name := el["value"]))
        return next((i for i, el in enumerate(now) if el["value"] == ways[0]), None), now

    async def rest(_s):
        pass

    app.do, app.lines, app.rest, app.frame = do, lines, rest, lambda: SimpleNamespace(width=W, height=H)
    i, now = asyncio.run(app.turn_list(None, ["Country 150"], [], shown()))
    assert now[i]["value"] == "Country 150" and seen >= set(names[:150]) and len(turns) < 40
    assert app.asked == {}  # the questions for the user; the pixels of the wheel stood there, and the end of a sent application failed


def test_an_answer_never_takes_the_place_of_another_fact(tmp_path):
    """24 December: the year of the high school diploma was written over the graduation date, and the next form was to get it."""
    file = details.make_file(str(tmp_path))
    file.write_text("Graduation date: May 2029\nGPA: 3.8\n")
    details.keep(str(tmp_path), {"When did you graduate from High School?": "2025", "What do you expect to be your graduation date?": "2028"})
    known = details.read(file.read_text())
    assert known["graduation date"] == "May 2029" and details.value_for("When did you graduate from High School?", known) == "2025"
    details.keep(str(tmp_path), {"GPA": "3.9"})  # said anew: that is a new answer
    assert details.read(file.read_text())["gpa"] == "3.9"
    details.keep(str(tmp_path), {"Graduation date": "Spring 2029"}, {"Graduation date": ["Fall 2028", "Spring 2029"]})
    assert details.read(file.read_text())["graduation date"] == "May 2029 | Spring 2029"  # one of the choices of one list


def test_a_choice_that_the_question_names_is_seen_as_picked():
    q = "Which of these three tracks (Machine Learning, Inference, Optimization) are you strongest in?"
    box = control("AXComboBox", q, 134, 395, 442, 21)
    picked = [text(q, 134, 376, 450, 15), text("Machine Learning", 135, 397, 112, 16), box]
    assert [f.value for f in forms.read_fields(picked, W, H)] == ["Machine Learning"]
    empty = [text(q, 134, 376, 450, 15), text("(Machine Learning, Inference, Optimization)", 134, 378, 300, 15), box]
    assert [f.value for f in forms.read_fields(empty, W, H)] == [""]


def test_five_forms_never_seen_before():
    """24 December, live: each of these was asked, and stands in the file."""
    me = SAM | {"gpa": "3.8", "degree": "Bachelor's Degree | BS", "major": "Mechanical Engineering", "address": "14 Harbor Ln", "city": "Lakewood", "state": "New Jersey", "zip code": "08701", "graduation date": "May 2029"}
    scale = [f"{n} out of {of}.0" for of in (4, 5) for n in ("4.0", "3.9", "3.8", "3.7")]
    q = "Undergrad GPA: Please convert your GPA to a 4.0 scale."
    assert details.value_for(q, me) == "3.8" and scale[choices.by_meaning(q, ["3.8"], scale, me)] == "3.8 out of 4.0"
    masters = 'Masters GPA: Please convert your GPA to a 4.0 scale. Select "Not Applicable" if you do not have a Masters GPA'
    assert details.value_for(masters, me).startswith("Not Applicable") and details.value_for(masters, me | {"degree": "Master's Degree"}) == ""
    assert details.value_for("Graduate GPA", me) == ""
    stem = "Are you majoring in STEM (Computer Science, Electrical Engineering, Mathematics, etc.)?"
    assert details.value_for(stem, me) == "Yes" and details.value_for(stem, me | {"major": "Film"}) == ""
    assert details.value_for("Legal Address", me) == "14 Harbor Ln, Lakewood, New Jersey 08701"


def test_a_box_that_only_says_yes_goes_by_its_question():
    q = "I understand that this position requires me to work on-site."
    for row in ([], [text(q, 119, 380, 400, 15)]):
        page = [*row, control("AXCheckBox", "Yes", 119, 400, 13, 14, value="0", group=q, required=True), text("Yes", 140, 399, 22, 16)]
        assert all(q in f.label for f in apply.grouped(forms.read_fields(page, W, H), page)), row


@pytest.mark.parametrize("last", ["Not Listed", "Other", None])
def test_a_date_after_the_end_of_the_list(last):
    """The months end in December 2028, and the last line is for all the others."""
    q, app, on = "Select your anticipated bachelor's degree graduation date", script(), {"typed": "", "picked": "", "open": False}
    months = [f"{m:02}/{y}" for y in (2025, 2026, 2027, 2028) for m in range(1, 13)] + ([last] if last else [])

    async def do(*lines):
        for line in lines:
            if line == "press escape":
                on["open"] = False
            on["typed"] = "" if line in ("press cmd+a", "press delete") else line[6:-1] if line.startswith("type ") else on["typed"]

    async def lines(_f, ways, _was, _s):
        rows = [n for n in months if on["typed"].lower() in n.lower()][:8]
        return apply.pick(field(), ways, rows, len(months) <= 8), [text(n, 120, 300 + 31 * i, 521, 31, ancestor=q) for i, n in enumerate(rows)]

    def field():
        return forms.Field(q, "popup", control("AXComboBox", q, 134, 270, 442, 21), on["picked"], known=app.known)

    async def click(_el, name="", *more):
        on["picked"] = name if name in months else on["picked"]
        await do(*more)

    async def again(_f, _s, test=None):
        return field()

    async def other(*a):
        return a[-2], a[-1]

    async def whole(_f, _w, _was, shown):
        return None, shown

    async def turned(*_a):
        return None, []

    async def rest(_s):
        pass

    app.do, app.lines, app.click, app.again, app.in_sight, app.whole_list, app.turn_list, app.rest = do, lines, click, again, other, whole, turned, rest
    done = asyncio.run(app.choose(field(), ["May 2029"], SimpleNamespace(controls=[])))
    assert (done, on["picked"]) == ((True, last) if last else (False, ""))
    assert not last or app.is_right(field(), ["May 2029"])


def test_a_line_is_pressed_where_it_is_and_not_where_it_was():
    """Live: "3.6 or above" was cut off by the window's edge; the page went up, percentages came into sight, and "70-79%" was pressed."""
    gpa = ["2.4 or below", "2.5 - 2.7 (out of 4.0)", "2.8 - 3.0 (out of 4.0)", "3.1 - 3.3 (out of 4.0)", "3.4 - 3.5 (out of 4.0)", "3.6 or above (out of 4.0)", "80% or above (Canadian Institutions)", "70-79% (Canadian Institutions)"]
    assert gpa[choices.by_meaning("What is your GPA", ["3.8"], gpa, {})] == "3.6 or above (out of 4.0)"
    assert choices.by_meaning("What is your GPA", ["3.8"], gpa[6:], {}) is None
    app, f = script(), forms.Field("What is your GPA", "popup", control("AXComboBox", "What is your GPA", 134, 769, 442, 21))
    before = [text(n, 120, 799 + 31 * i, 521, 31 if i < 5 else 9) for i, n in enumerate(gpa[:6])]
    after = [text(n, 120, 715 + 31 * i, 521, 31) for i, n in enumerate(gpa)]
    finds = [5, None]

    async def nothing(*_a):
        return None

    async def lines(*_a):
        return finds[at], after if at == 0 else [el for el in after if el["value"] != gpa[5]]

    app.turn, app.rest, app.lines = nothing, nothing, lines
    for at in (0, 1):
        i, shown = asyncio.run(app.in_sight(f, ["3.8"], [], 5, before))
        assert (shown[i]["y"] if i is not None else None) == (870 if at == 0 else None)
    finds[0] = None  # not known by its meaning any more: it is the line of that name all the same
    at = 0
    i, shown = asyncio.run(app.in_sight(f, ["3.8"], [], 5, before))
    assert shown[i]["value"] == gpa[5]


def test_what_kind_of_visa_when_none_is_needed():
    q = "If yes, what kind? (If you do not require work authorization sponsorship please select Not Applicable.)"
    assert details.value_for(q, {"sponsorship": "No"}).startswith("Not applicable") and details.value_for(q, {"sponsorship": "Yes"}) == "" == details.value_for(q, {})


def test_the_same_question_twice_on_one_page():
    """The site's own "How did you hear about this job?", and the company's: the second stayed empty, and three optional fields were asked for."""
    q, app = "How did you hear about this job?", script()
    values, done = {100: "LinkedIn", 400: ""}, []

    def page():
        return SimpleNamespace(fields=[forms.Field(q, "popup", control("AXComboBox", q, 134, y, 442, 21), v, required=True) for y, v in values.items()], controls=[])

    async def read():
        return page()

    async def no_file(_page):
        return False

    async def field(f, _page):
        done.append(f.el["y"])
        values[f.el["y"]] = "LinkedIn"

    app.read, app.file, app.field, app.reachable = read, no_file, field, lambda *_a: True
    asyncio.run(app.screen())
    assert done == [100, 400]
    values[400], app.open = "", {q: ("", [], True)}  # asked for already: no second try
    done.clear()
    asyncio.run(app.screen())
    assert done == []


def test_a_list_with_a_single_choice():
    q = "Please acknowledge the policies"
    box = control("AXComboBox", q, 134, 134, 442, 21)
    one = text("I acknowledge the above policies", 120, 164, 521, 31, ancestor=q)
    behind = text("Voluntary Self-Identification Questions", 134, 190, 400, 15, ancestor="Job Application")
    assert apply.Application.owned(box, [one, behind]) == [one]
    assert apply.Application.owned(box, [text("This is required", 134, 160, 100, 15, ancestor=q), behind]) == []


def test_a_long_question_is_shortened_and_still_says_who_it_is_about():
    kin = "Do you have any relatives that are currently employed by the Federal Government, a contractor (including subsidiaries, parents, and affiliates) that performs work for the U.S. Department of Defense (or any of its sub-agencies, e.g. the Navy), serves in the Military, and/or is a Political Appointee?"
    assert apply.in_short(kin) == kin
    legal = "Lumen Inc. adheres to applicable laws and regulations in relation to government officials given inherent corruption risk. A government official is any person who works for a government agency, a state-owned company, etc. in the U.S. or elsewhere. Are you related to a government official?"
    assert apply.in_short(legal) == "Are you related to a government official?"
    tell = "Tell us about a project you built on your own initiative, outside of required schoolwork. This could be a startup, an open-source project, or a tool that others use, and it does not have to be finished. What problem were you solving, and what was your role?"
    assert apply.in_short(tell).startswith("Tell us about a project") and apply.in_short(tell).endswith("what was your role?")
    assert apply.in_short("Word " * 80).endswith("...") and len(apply.in_short("Word " * 80)) < 190


@pytest.mark.parametrize("fits", [True, False])
def test_a_short_list_does_not_send_the_page_to_its_top(fits):
    """Live: four choices were all there was. The wheel went back "to the top of the list", the page flew away, and the user
    was asked for a choice without being told which there are."""
    names = ["Graduated", "Before July 2027", "December 2027", "2028"] if fits else [f"Class of {y}" for y in range(2000, 2012)]
    app, at, turns = script(), 0 if fits else len(names) - 4, []

    def shown():
        return [text(n, 120, 341 + 31 * i, 521, 31) for i, n in enumerate(names[at : at + 4])]

    async def turn(_el, dy):
        nonlocal at
        turns.append(dy)
        at = max(0, min(len(names) - 4, at + round(dy / 31)))

    async def lines(_f, ways, _was, _s):
        now = shown()
        return next((i for i, el in enumerate(now) if el["value"] in ways), None), now

    async def rest(_s):
        pass

    app.turn, app.lines, app.rest = turn, lines, rest
    i, now = asyncio.run(app.turn_list(None, ["2029" if fits else "Class of 2001"], [], shown()))
    if fits:
        assert i is None and [el["value"] for el in now] == names and all(abs(dy) < 300 for dy in turns)
    else:  # it was open at its end: from its top once more
        assert now[i]["value"] == "Class of 2001"


def test_several_answers_in_one_reply_with_a_sentence_among_them():
    when, full, there, project, visa = "What is your availability for a summer internship (approximate dates)?", "Are you available to work full-time (40 hours per week)?", "Are you available to work onsite?", "What's the most challenging project you've worked on?", "Is your eligibility based on a work visa?"
    ask = {when: [], full: ["Yes", "No"], there: ["Yes", "No"], project: [], visa: ["Yes", "No"]}
    said = "May 20 to August 15, yes, yes, building a scheduling tool for my robotics club, and no"
    assert list(details.replies(said, ask, list(ask)).values()) == ["May 20 to August 15", "Yes", "Yes", "building a scheduling tool for my robotics club", "No"]
    less = said.replace("yes, yes", "yes")  # one is missing: nobody can tell which, so it is asked again, and is no request for the screen
    assert details.replies(less, ask, list(ask)) == {} and details.loose_answer(less)
    assert not details.loose_answer("no, no, scroll down") and not details.loose_answer("yes, stop, close that window")


def test_a_graduate_program_and_another_country():
    me = SAM | {"school": "Harborview State University", "degree": "Bachelor's Degree | BS", "graduation date": "May 2099", "country": "United States of America"}
    for q in ("Are you currently enrolled in a Graduate program in the U.S?", "Are you currently enrolled in a Master's or PhD program?", "Are you located in Qatar?", "Do you live in Mexico or Canada?"):
        assert details.value_for(q, me) == "No", q
    for q in ("Are you enrolled in a graduate program or a recent graduate?", "Are you currently enrolled in a degree program and will graduate in 2028?", "Are you located in Doha?"):
        assert details.value_for(q, me) == "", q
    assert details.value_for("Are you currently enrolled in a Master's program?", me | {"degree": "Master's Degree"}) == ""
    assert details.value_for("Preferred Pronoun", me | {"pronouns": "They/them"}) == "They/them"
