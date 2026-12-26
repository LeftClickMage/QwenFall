"""25 December: the rest of an application without Simplify, drawn after the owner's pictures of it: schools, five questions,
disability, the school year, papers that nobody needs, and a last page with lines of dashes in boxes, boxes to tick under long
declarations, and a name to sign with. "Please make qwenfall be able to do it, no supporting documents". Made up."""

import asyncio

import pytest

from test_apply_dec24 import no_waiting  # noqa: F401
from test_apply_over_the_job_dec25 import Over, resume  # noqa: F401
from test_sheet_dec22 import H, W, control, text

from qwenfall import details
from qwenfall.brain import apply, choices, declare, forms
from qwenfall.brain.forms import Field

TODAY = {"Year": "2026", "Month": "December", "Day": "25"}
DASHES = "-" * 104
YEARS = ["Freshman", "Sophomore", "Junior", "Senior", "5th Year Bachelor's", "Graduate Student (e.g. master's, doctorate, etc.)", "Other (please specify on your resume)", "I will graduate before the Fall 2027 semester"]
CERTIFY = ("I certify that all of the information provided in this employment application is true and complete to the best of my knowledge. I understand that if I falsify such information or omit pertinent facts it may disqualify me "
           "from further consideration for employment. I understand that all employment offers are contingent upon successful completion of the pre-employment process, including all background checks.")  # fmt: skip
AUTHORIZE = ("I hereby authorize and request any present or former employer, educational institution, law enforcement department or agency, court, credit bureau, or other persons having personal factual knowledge about me to furnish "
             "the Harbor Office with any and all information in their possession. I also agree to release from all liability all persons, schools, companies or other entities supplying such information.")  # fmt: skip
SIGN = ("By signing the application via electronic signature, I agree that my electronic signature is the legally binding equivalent of my handwritten signature. I further agree that by electronically signing this application, "
        "I understand, agree to comply, and consent to be legally bound by its terms and conditions.")  # fmt: skip
RACES = ["American Indian or Alaska Native- A person having origins in any of the original peoples of North and South America (including Central America) and who maintains tribal affiliation or community attachment;",
         "Asian- A person having origins in any of the original peoples of the Far East, Southeast Asia, or the Indian Subcontinent, including, for example, Cambodia, China, Indian, Korea, Malaysia, Pakistan, the Philippine Islands, Thailand, and Vietnam;",
         "Black or African American- A person having origins in any of the black racial groups of Africa;", "Native Hawaiian or Pacific Islander- A person having origins in any of the peoples of Hawaii, Guam, Samoa, or other Pacific Islands;",
         "White- A person having origins in any of the original peoples of Europe, the Middle East, or North Africa;", "I do not wish to self identify (if you select this option, please also select 'I do not wish to self identify' for question 2);"]  # fmt: skip
RELATIVES, BEFORE = "Do you have any relatives currently employed by the Harbor Office or FERRY?", "Have you previously participated in an internship program with the Harbor Office?"
SCHOOL_YEAR = "What will be your school year during the Fall 2027 semester? Note: prior to starting an internship at Harbor Office, a background check will be conducted to verify your educational history."
VETERAN = "4) Are you an active, reserve (including the National Guard), retired, or separated veteran of the United States Armed Forces?"
# What each step asks, from top to bottom: (kind, question, choices).
STEPS = {
    4: [("radio", "Are you authorized to work in the United States?", ["Yes", "No"]), ("radio", "Will you now or in the future require sponsorship to work in the United States?", ["Yes", "No"]),
        ("radio", "Were you previously employed by the Harbor Office or FERRY?", ["Yes", "No"]), ("list", RELATIVES, ["Yes", "No"]), ("list", BEFORE, ["Yes", "No"])],
    5: [("said", "You are considered to have a disability if you have a physical or mental impairment or medical condition that substantially limits a major life activity.", []),
        ("radio", "Please check one of the boxes below:", ["Yes, I have a disability (or previously had a disability)", "No, I don't have a disability", "I don't wish to answer"]), ("date", "Date", ["2026", "December", "25"]),
        ("said", "Reasonable Accommodation Notice", [])],
    6: [("said", "Please answer the following questions below to be considered for this position.", []), ("list", SCHOOL_YEAR, YEARS)],
    7: [("said", "This section is not required unless it is explicitly stated in the job description.", []), ("file", "Supporting Documentation", []), ("file", "Supporting Documentation", [])],
    8: [("said", "Diversity", []), ("list", "1) Gender", ["Male", "Female", "I do not wish to self-identify"]),
        ("dashes", "Race/Ethnicity: If you do not wish to self-identify your Race/Ethnicity, please select \u201cI do not wish to self-identify\u201d for BOTH questions 2 and 3.", []),
        ("radio", "2) Are you Hispanic or Latino? - A person of Mexican, Puerto Rican, Cuban, Central or South American, or other Spanish culture or origin, regardless of race.",
         ["Yes", "No", "I do not wish to self-identify (if you select this option, please also select 'I do not wish to self-identify' for question 3)"]),
        ("checks", "3) What is your race? Select one or more", RACES), ("dashes", "Veteran Status:", []), ("list", VETERAN, ["Yes", "No", "I do not wish to self-identify"]), ("dashes", "Electronic Signature", []),
        ("tick", CERTIFY, ["Yes, I certify"]), ("tick", AUTHORIZE, ["Yes, I authorize"]), ("tick", SIGN, ["Yes, I agree"]), ("text", "Your Name", [])],
}  # fmt: skip
NAMES = {3: "Review Your Application", 4: "Prescreen Questions", 5: "Voluntary Self-Identification of Disability", 6: "Job Specific Questions", 7: "Supporting Documentation", 8: "Diversity"}
FACTS = details.read("""Legally authorized to work: Yes
Need sponsorship: No
Previously worked here: No
Do you have friends or relatives employed by this company?: No
Gender: Female
Are you Hispanic or Latino?: No
Race: White
Veteran status: I am not a protected veteran | I am not a veteran
Have you ever served in the U.S. armed forces?: No
Disability status: No, I do not have a disability
Graduation date: May 2029
School start year: 2025
School: Lakewood University
Degree: Bachelor's Degree | BS
Major: Data Science
Full name: Sam Rivers""")


class Rest(Over):
    """Steps 3 to 8, each as long as it is, with the wheel turning it."""

    sends_all = True  # an app before 25 December sent the first 120 letters of a text and no more

    def __init__(self, resume, stage=4, grouped=False, **known):  # noqa: F811
        self.grouped, self.said, self.opens, self.tall = grouped, {}, {}, 0
        super().__init__(resume, stage=stage, **(FACTS | known))

    def step(self):
        head = [control("AXButton", "", 1000, 67, 34, 34, label="Close"), text(NAMES[self.stage] if self.stage < 9 else "", 631, 101, 305, 28), text("SUMMER INTERN, DATA ENGINEERING", 576, 158, 415, 14)]
        if self.stage == 9:
            return [text("Thank you for applying!", 600, 200, 400, 40)]
        out, y = [*head, text(f"STEP {self.stage} OF 8", 541, 192, 85, 14)], 260
        if self.stage == 3:
            said = "Lakewood University - Bachelor of Science , 2029-05"
            out += [text("Education History", 544, y, 145, 18), control("AXButton", "ADD NEW EDUCATION HISTORY", 560, y + 90, 512, 48), text("Lakewood University", 620, y + 170, 130, 16), text("2029-05", 620, y + 194, 54, 14),
                    control("AXButton", "", 853, y + 214, 62, 32, label=f"Edit ({said})"), control("AXButton", "", 915, y + 214, 83, 32, label=f"Delete ({said})")]  # fmt: skip
            y += 280
        for n, (kind, q, options) in enumerate(STEPS.get(self.stage, [])):
            lines = len(q) // 64 + 1
            tall = 22 * lines
            out.append({**text(q[:120], 550, y, 500, tall), **({"full": q} if len(q) > 120 and self.sends_all else {})})  # as the app sends it
            if kind in ("radio", "checks"):  # as the real page has it, at the end of the last line
                out.append(text("(required)", 550 + 7 * (len(q) % 64), y + tall - 16, 62, 14))
            y += tall + 12
            if kind == "list":
                out.append({**control("AXPopUpButton", "", 550, y, 543, 40, required=True), **({"value": self.said[q]} if q in self.said else {}), "id": q})
                y += 70
            elif kind in ("dashes", "text"):
                out.append({**control("AXTextField", q if kind == "text" else "", 550, y, 543, 40, required=kind == "text"), **({"value": DASHES if kind == "dashes" else self.said[q]} if kind == "dashes" or q in self.said else {}), "id": q})
                y += 70
            elif kind in ("radio", "checks", "tick"):
                for i, c in enumerate(options):
                    h = 22 * (len(c) // 62 + 1)
                    on = i in self.said.get(q, set()) if kind == "checks" else self.said.get(q) == c
                    out += [{**control("AXRadioButton" if kind == "radio" else "AXCheckBox", c, 560, y + h // 2 - 15, 31, 31, value="1" if on else "0", **({"required": True} if kind == "radio" else {})), "id": f"{n}|{i}", **({"group": q} if self.grouped else {})}, text(c, 601, y, 410, h)]
                    y += h + 30
                y += 20
            elif kind == "date":
                for part, x, w in (("Year", 550, 190), ("Month", 748, 235), ("Day", 990, 100)):
                    out += [text(part, x + 14, y - 8, 30, 11), {**control("AXPopUpButton", "", x, y, w, 40, value=self.said.get(f"Date {part}", TODAY[part])), "id": f"Date {part}"}]
                y += 80
            elif kind == "file":
                out.append({**control("AXButton", "SELECT FILE", 560, y, 110, 30), "id": f"file {n}"})
                y += 60
        for name in (("BACK", "SUBMIT") if self.stage == 8 else ("NEXT", "BACK")) + ("CONTINUE LATER", "CANCEL"):
            out.append(control("AXButton", name, 545, y, 560, 36))
            y += 52
        self.tall = y
        return out

    def all(self):
        shown = super().all()
        lines = next((c for _, q, c in STEPS.get(self.stage, []) if q == self.open_list), [])
        return [*(control("AXMenuItem", n, 560, 300 + 24 * i, 300, 24, layer="menu") for i, n in enumerate(lines)), *shown]

    def pressed(self, hit):
        name, asks = hit.get("title") or hit.get("label") or "", STEPS.get(self.stage, [])
        self.names.append(name or hit.get("id"))
        if hit["role"] == "AXMenuItem":
            self.said[self.open_list], self.open_list = name, ""
        elif hit["role"] == "AXPopUpButton":
            self.open_list = hit["id"]
        elif hit["role"] in ("AXRadioButton", "AXCheckBox"):
            n, i = map(int, hit["id"].split("|"))
            kind, q, options = asks[n]
            if kind == "checks":
                self.said.setdefault(q, set()).symmetric_difference_update({i})
            else:
                self.said[q] = options[i] if self.said.get(q) != options[i] else ""
        elif name == "NEXT":
            if not self.lacks():
                self.go_to(self.stage + 1)
        elif name == "SUBMIT":
            self.go_to(9)
        elif name == "SELECT FILE":
            self.picker = True
        else:
            self.focus = hit.get("id") or name

    def lacks(self):
        return [q for kind, q, _ in STEPS.get(self.stage, []) if kind in ("radio", "list", "checks") and not self.said.get(q)]

    def do(self, line):
        verb, _, rest = line.partition(" ")
        if verb == "scroll":
            self.did.append(line)
            self.at = max(0, min(max(0, self.tall - H + 60), self.at + int(line.split()[4])))
            self.refresh()
            return None
        if verb == "type" and not self.picker and self.focus:
            self.did.append(line)
            self.said[self.focus] = rest.strip('"')
            self.refresh()
            return None
        return super().do(line)


US = "Harbor Office of Lakewood and Trenton"
TITLE = f"Summer Intern, Data Engineering in Lakewood, NJ - {US} \u2014 Little Zen"
MAY_SIGN = {f"{declare.question(US)} ({US})".lower(): "Yes"}


def begun(resume, stage, **known):  # noqa: F811
    page = Rest(resume, stage=stage, **known)
    page.app_title = lambda: TITLE
    return page


@pytest.mark.parametrize("grouped", [False, True])
def test_from_the_schools_to_the_last_button(resume, grouped):  # noqa: F811
    page = begun(resume, 3, **MAY_SIGN, **{details.SENDS: "Yes"})
    page.grouped = grouped
    said, got = asyncio.run(page.go()), page.said
    assert page.stage == 8 and "SUBMIT" not in page.names, (page.stage, said)
    assert [got[q] for _, q, _ in STEPS[4]] == ["Yes", "No", "No", "No", "No"]
    assert got["Please check one of the boxes below:"] == "No, I don't have a disability" and got[SCHOOL_YEAR] == "Junior"
    assert got["1) Gender"] == "Female" and got[STEPS[8][3][1]] == "No" and got[STEPS[8][4][1]] == {4} and got[VETERAN] == "No" and got["Your Name"] == "Sam Rivers"
    assert got[CERTIFY] and got[AUTHORIZE] and got[SIGN]
    assert "I ticked 3 declarations" in said and "furnish" in said.lower() or "authorize and request" in said
    assert "is yours" in said  # signed: they press it, though the file says that it may send
    assert not any(q in got for q in ("Veteran Status:", "Electronic Signature", STEPS[8][2][1])) and not any(k.startswith("Date") for k in got)
    assert not {"SELECT FILE", "CANCEL", "CONTINUE LATER", "BACK", "ADD NEW EDUCATION HISTORY"} & set(page.names) and not any(n.startswith(("Delete", "Edit")) for n in page.names)


def test_declarations_are_asked_about_once_for_this_company(resume):  # noqa: F811
    page = begun(resume, 8)
    said = asyncio.run(page.go())
    assert f"for {US} and sign with my name" in " ".join(said.split()) and "background checks" in said and "your credit" in said and "liability" in said and "one question" in said
    assert not any(page.said.get(q) for q in (CERTIFY, AUTHORIZE, SIGN)) and page.said["1) Gender"] == "Female" and "SUBMIT" not in page.names
    assert apply.file_key(declare.question(US), US, "Yes").lower() in MAY_SIGN  # what the file keeps is what is looked for
    page.form_details |= MAY_SIGN
    page.did, page._script, page._script_task, page._form = [], None, None, None
    assert "I ticked 3 declarations" in asyncio.run(page.go()) and all(page.said[q] for q in (CERTIFY, AUTHORIZE, SIGN)) and page.stage == 8


@pytest.mark.parametrize("known", [{f"{declare.question('Lumen')} (Lumen)".lower(): "Yes"}, {details.CONSENT: "Yes"}, {details.TERMS: "Yes"}])
def test_a_yes_to_something_else_is_no_yes_to_these(resume, known):  # noqa: F811
    page = begun(resume, 8, **known)
    assert "one question" in asyncio.run(page.go()) and not any(page.said.get(q) for q in (CERTIFY, AUTHORIZE, SIGN))


def test_after_a_no_they_are_left(resume):  # noqa: F811
    page = begun(resume, 8, **{declare.question(US).lower(): "No"})
    said = asyncio.run(page.go())
    assert "is yours" in said and "SUBMIT" not in page.names and "I ticked" not in said and not any(page.said.get(q) for q in (CERTIFY, AUTHORIZE, SIGN))


def test_which_boxes_are_declarations():
    app = apply.Application(type("B", (), {"form_details": MAY_SIGN, "_log": lambda *_, **__: None})())
    app.left.company = US
    box = lambda name, over: Field(name, "check", {}, hint=over)  # noqa: E731
    assert all(app.declares(box(n, t)) and app.signs(box(n, t)) for n, t in (("Yes, I certify", CERTIFY), ("Yes, I authorize", AUTHORIZE), ("I agree", SIGN)))
    assert not app.declares(box("Yes, I agree", "I would like to receive text messages and newsletters, and I authorize the company to use my number for marketing and promotions."))
    assert not app.declares(box("Data Science", CERTIFY)) and not app.declares(box("Yes, I agree", "Terms"))
    court = box("Yes, I agree", SIGN + " All disputes are settled by binding arbitration.")
    assert app.declares(court) and not app.signs(court)


@pytest.mark.parametrize(
    ("question", "known", "says"),
    [(SCHOOL_YEAR, {}, "Junior"), ("What is your class standing in Spring 2027?", {}, "Sophomore"), ("Class year in Fall 2028", {}, "Senior"), ("School year in the Fall of 2025", {}, "Freshman"),
     (SCHOOL_YEAR, {"school start year": "2024"}, ""), (SCHOOL_YEAR, {"graduation date": "December 2028", "school start year": ""}, "Junior"), ("Class year in Fall 2029", {}, ""), ("School year in Summer 2027", {}, ""),
     ("When does your school year begin in Fall 2027?", {}, ""), ("What school year do you graduate, Spring 2029?", {}, ""), (SCHOOL_YEAR, {"degree": "Master of Science"}, ""), (SCHOOL_YEAR, {"graduation date": ""}, ""),
     ("Can you start in Fall 2027?", {}, ""), ("What is your school year?", {}, "")],
)  # fmt: skip
def test_the_school_year_follows_from_the_graduation(question, known, says):
    assert (details.school_year(question, FACTS | known) or [""])[0] == says


def test_the_company_by_a_part_of_its_name():
    own = "The Harbor Office of Lakewood and Trenton"
    assert apply.nameless("Were you previously employed by the Harbor Office or FERRY?", own) == "Were you previously employed by this company?"
    assert apply.nameless(BEFORE, own) == "Have you previously participated in an internship program with this company?"
    assert apply.nameless("Were you ever employed by the Harbor Office or a contractor of it?", own) == "Were you ever employed by this company or a contractor of it?"
    assert "Bank" in apply.nameless("Do you have an account at a Bank?", "Bank of Lakewood")  # one plain word is no name of a company


@pytest.mark.parametrize(
    ("label", "plain"),
    [("2) Are you Hispanic or Latino? - A person of Mexican, Puerto Rican origin.", "Are you Hispanic or Latino?"), ("1) Gender", "Gender"), ("Are you over 18?", ""), ("What is your GPA? (4.0 scale)", "What is your GPA?"), ("3 references", "")],
)  # fmt: skip
def test_a_question_without_its_number_and_explanations(label, plain):
    assert choices.plain_question(label) == plain


def test_a_line_of_dashes_is_no_box():
    page = [text("Veteran Status:", 547, 251, 97, 14), control("AXTextField", "Veteran Status:", 547, 270, 473, 35, value=DASHES), text("Phone", 547, 331, 97, 14), control("AXTextField", "Phone", 547, 350, 473, 35, value="---")]
    assert [f.label for f in forms.read_fields(page, W, H)] == ["Phone"]


def test_please_check_one_of_the_boxes():
    assert choices.says_itself("Please check one of the boxes below:", STEPS[5][1][2]) == "Disability status" and choices.says_itself("Select one", ["I am a veteran", "I am not"]) == "Veteran status"
    assert choices.says_itself("Please check one of the boxes below:", ["Day", "Night"]) == "" and choices.says_itself("Do you have a disability?", STEPS[5][1][2]) == ""


def test_of_a_cut_declaration_nothing_is_ticked(resume):  # noqa: F811
    page = begun(resume, 8, **MAY_SIGN)
    page.sends_all = False
    said = " ".join(asyncio.run(page.go()).split())
    assert "only the beginning" in said and not any(page.said.get(q) for q in (CERTIFY, AUTHORIZE, SIGN)) and "SUBMIT" not in page.names


@pytest.mark.parametrize("stars", [[], [text("(required)", 600, 154, 62, 14)]])
def test_what_stands_far_down_in_a_declaration_is_read(stars):
    long = SIGN + " All disputes are settled by binding arbitration."
    app = apply.Application(type("B", (), {"form_details": MAY_SIGN, "_log": lambda *_, **__: None})())
    app.left.company = US
    for more, cut in (({"full": long}, False), ({}, True)):
        page = [{**text(long[:120], 550, 50, 450, 120), **more}, *stars, control("AXCheckBox", "Yes, I agree", 560, 180, 31, 31, value="0"), text("Yes, I agree", 601, 188, 68, 14)]
        box = next(f for f in apply.grouped(forms.read_fields(page, W, H), page) if f.kind == "check")
        assert app.declares(box) and not app.signs(box) and box.cut is cut and ("arbitration" in box.hint) is not cut
