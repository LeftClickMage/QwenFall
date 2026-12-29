"""28 December: what other application systems do, and the one that the script was built on does not. The pages here are
lists of controls written by hand; everything on them is made up."""

import asyncio

from tantis import details, jobs
from tantis.brain import anyform, apply, forms
from tantis.brain.history import WorkHistory

from test_sheet_dec22 import control, text

CASEY = {"gender": "", "city": "Lakewood", "state": "New Jersey", "country": "United States"}


def field(label, kind="text", options=(), value="", y=100, **el):
    return forms.Field(label, kind, control("AXTextField", "", 100, y, 300, 24, **el), value, False, [(o, control("AXMenuItem", o, 100, y + 30 * i, 100, 24)) for i, o in enumerate(options)])


def test_two_buttons_under_a_question_are_its_answers_and_what_was_pressed_is_remembered():
    page = [text("Are you authorized to work in the US? *", 100, 200, 300), control("AXButton", "Yes", 100, 230, 60, 30), control("AXButton", "No", 170, 230, 60, 30)]
    [f] = anyform.more([], page, {})
    assert (f.label, f.kind, f.required, [n for n, _ in f.options], f.value) == ("Are you authorized to work in the US? *", "radio", True, ["Yes", "No"], "")
    [again] = anyform.more([], page, {f.key: "Yes"})
    assert again.value == "Yes"


def test_buttons_that_ask_nothing_are_left_as_they_are():
    page = [text("Delete this draft", 100, 200, 300), control("AXButton", "Yes", 100, 230, 60, 30), control("AXButton", "No", 170, 230, 60, 30)]
    assert anyform.more([], page, {}) == []


def test_number_beside_the_kind_of_phone_is_the_phone_number():
    number = field("Number", y=160)
    anyform.phone_numbers([field("Phone Type", "popup", y=100), number])
    assert number.asks == "Phone number"
    alone = field("Number", y=600)
    anyform.phone_numbers([field("Phone Type", "popup", y=100), alone])
    assert not alone.asks


def test_a_box_for_a_name_under_a_declaration_is_a_signature():
    page = [text("I certify that everything in this application is true.", 100, 200, 400)]
    [f] = [field("Full Name", y=260)]
    anyform.signatures([f], page)
    assert "certify" in f.el["signature"]
    # With a form full of the user's own boxes over it, a name is a name.
    first, name = field("First Name", y=100), field("Full Name", y=260)
    anyform.signatures([first, name], page)
    assert "signature" not in name.el


def test_the_box_that_says_a_person_is_here_is_never_ticked():
    robot = field("I\u2019m not a robot", "check")
    assert anyform.more([robot], [], {}) == []


def test_a_list_that_says_no_selection_is_empty():
    assert forms._EMPTY.fullmatch("No Selection") and forms._EMPTY.fullmatch("Make a selection")


def test_the_country_code_of_a_phone_is_their_country():
    assert details.value_for("phone country", CASEY) == "United States"


def test_an_address_typed_twice_is_their_address():
    for label in ("Retype Email Address", "Confirm your email", "Verify e-mail"):
        assert details.kind_of(label) == "email", label
    assert details.kind_of("Primary Number") == "phone"


def test_a_voluntary_question_that_their_file_says_nothing_of_is_declined():
    f = field("Gender", "radio", ["Male", "Female", "Decline to self-identify"])
    assert any("decline" in w.lower() for w in apply.declines(f))
    assert apply.declines(field("Are you willing to relocate?", "radio", ["Yes", "No"])) == []


def test_a_city_of_another_state_is_not_theirs():
    f = field("City", "text", value="Lakewood, Ohio, United States")
    f.known = CASEY
    assert not apply.agrees(f, ["Lakewood"])
    names = ["Lakewood, Ohio, United States", "Lakewood, New Jersey, United States"]
    assert apply.pick(f, ["Lakewood"], names) == 1


def test_a_start_year_under_a_job_is_not_the_day_they_can_start():
    f = field("Start Year", y=200)
    forms.by_section([f], [(100, "Work Experience 1", "jobs")])
    assert f.others


def job_page():
    """Two blocks of boxes for jobs, the button that adds one, and the schools under it."""
    rows = [("Job Title", 200), ("Company", 240), ("Start Year", 280), ("Job Title", 400), ("Company", 440), ("Start Year", 480), ("To (Actual or Expected)", 700)]
    fields = [field(name, y=y) for name, y in rows]
    controls = [text("Work Experience", 100, 150, 200), control("AXButton", "Add Another", 100, 540, 120, 30), text("Education", 100, 600, 200)]
    return fields, controls


def test_each_job_has_its_own_boxes_and_a_school_date_is_no_job_date():
    fields, controls = job_page()
    w = WorkHistory()
    w.inline, w._controls, w.page_now = True, controls, controls
    first, second = w.job_boxes(fields, 0), w.job_boxes(fields, 1)
    assert set(first) == set(second) == {"title", "company", "start year"}
    assert [first["start year"].el["y"], second["start year"].el["y"]] == [280, 480]
    assert w.job_boxes(fields, 2) == {}


def test_months_of_two_digits_come_first_as_digits():
    job = jobs.Job(title="Barista", company="Corner Books", start="2025-06", end="2025-08")
    f = field("From (month)", y=100)
    f.hint = "MM"
    assert WorkHistory._ways(job, "start month", f)[0].isdigit()


def test_a_plain_box_for_a_file_is_a_button_and_what_is_in_it_is_read():
    empty = control("AXButton", "", 229, 470, 203, 19, label="Resume * Browse\u2026 No file selected.")
    [button] = forms.with_lists([empty])
    assert (button["role"], button["title"], button["label"]) == ("AXButton", "Browse\u2026", "")
    button, said = forms.with_lists([{**empty, "label": "Resume * Browse\u2026 Casey_Resume.pdf"}])
    assert button["title"] == "Browse\u2026" and (said["role"], said["value"]) == ("AXStaticText", "Casey_Resume.pdf")
    other = control("AXButton", "Choose a plan", 0, 0, 100, 20)
    assert forms.with_lists([other]) == [other]


def test_a_radio_that_is_one_element_with_its_name_is_pressed_on_its_circle_when_the_middle_did_nothing():
    pressed = []

    class Safari(apply.Application):
        def __init__(self):
            self.taken, self.pressed_blind = {}, {}

        async def click(self, el, name=""):
            pressed.append(el["w"])

        async def again(self, f, seconds, test):
            f.value = "No" if pressed[-1] == 16 else ""
            return f

        def is_right(self, f, ways):
            return f.value == "No"

    f = forms.Field("Worked here before?", "radio", control("AXRadioButton", "", 100, 100, 42, 16), "", True, [("No", control("AXRadioButton", "No", 100, 100, 42, 16))])
    assert asyncio.run(Safari().pick_radio(f, ["No"], None)) and pressed == [42, 16]


def test_safaris_box_for_a_file_is_named_after_what_is_in_it():
    empty = control("AXButton", "no file selected", 488, 399, 208, 16, value="no file selected")
    [button] = forms.with_lists([empty])
    assert button["title"] == "Browse\u2026"
    button, said = forms.with_lists([control("AXButton", "Casey_Resume.pdf", 488, 399, 208, 16, value="Casey_Resume.pdf")])
    assert button["title"] == "Browse\u2026" and said["value"] == "Casey_Resume.pdf"
    link = control("AXButton", "Handbook.pdf", 0, 0, 100, 20)
    assert forms.with_lists([link]) == [link]


def test_the_titles_of_the_next_questions_are_not_choices():
    size, link = field("T-shirt size", "popup", y=100), field("Link to your resume or portfolio", y=300)
    page = apply.Page(None, [], [size, link], None)
    assert apply.before_the_next(size, page, ["S", "M", "XL", "Link to your resume or portfolio", "Why are you here? *"]) == ["S", "M", "XL"]
    assert apply.before_the_next(link, page, ["T-shirt size", "S"]) == ["T-shirt size", "S"]


def test_a_cookie_banner_is_refused_and_never_accepted():
    said = text("We use cookies to improve your experience.", 100, 700, 400)
    accept, reject = control("AXButton", "Accept all", 100, 740, 100, 30), control("AXButton", "Reject all", 220, 740, 100, 30)
    assert apply.cookie_refusal([said, accept, reject])["title"] == "Reject all"
    assert apply.cookie_refusal([said, accept]) is None
    assert apply.cookie_refusal([control("AXButton", "Decline", 100, 740, 100, 30)]) is None


def test_a_session_that_ran_out_is_known_by_what_it_says():
    assert apply._EXPIRED.search("Your session has expired") and apply._EXPIRED.search("You have been signed out.")
    assert not apply._EXPIRED.search("This offer has expired")


def test_a_shared_app_does_not_stop_the_script():
    from types import SimpleNamespace

    from tantis.brain.apply import ApplySteps
    from tantis.commands import NORM1000

    b = SimpleNamespace(cfg=SimpleNamespace(dry_run=False, guide=False), provider=SimpleNamespace(brief=True), space=NORM1000, eyes=object(), controls=object())
    assert ApplySteps._leads_shared(b)
    for k, v in (("eyes", None), ("controls", None), ("provider", SimpleNamespace())):
        assert not ApplySteps._leads_shared(SimpleNamespace(**{**vars(b), k: v}))
    assert not ApplySteps._leads_shared(SimpleNamespace(**{**vars(b), "cfg": SimpleNamespace(dry_run=False, guide=True)}))


def test_what_stays_empty_is_named_at_the_end():
    from types import SimpleNamespace

    from tantis.brain.apply import Application, Left, Page
    from tantis.brain.forms import Field

    def box(name, value="", kind="text", required=False):
        return Field(name, kind, {"role": "AXTextField", "x": 10, "y": 10, "w": 100, "h": 20}, value, required)

    a = SimpleNamespace(left=Left(), unread={}, key=lambda f: f.key, declares=lambda f: False, ways=lambda f: ["x"] if f.label == "City" else [])
    a.note_blank_files = Application.note_blank_files
    fields = [box("GitHub URL"), box("City"), box("Full Name", required=True), box("Send me news", kind="check"), box("If yes, which one?"), box("Middle Initial")]
    Application.note_blank(a, fields)
    assert list(a.left.blank) == ["GitHub URL", "Middle Initial"]
    Application.note_blank(a, [box("Middle Initial", "Q")])
    assert Application.left_empty(a).endswith('I have no answer: "GitHub URL".')
    a.left.blank = {f"Question {i}": None for i in range(10)}
    assert Application.left_empty(a).endswith('"Question 5" and 4 more.')

    def el(role, title, y):
        return {"role": role, "title" if role != "AXStaticText" else "value": title, "x": 10, "y": y, "w": 200, "h": 20}

    a.left.blank = {}
    page = Page.__new__(Page)
    page.controls = [el("AXStaticText", "Cover Letter", 100), el("AXButton", "Upload a cover letter", 140), el("AXStaticText", "Transcript", 400), el("AXStaticText", "transcript.pdf", 430), el("AXButton", "Attach", 470)]
    Application.note_blank_files(a, page)
    assert list(a.left.blank) == ["Cover Letter"]


def test_a_name_typed_as_a_signature_is_not_called_a_tick():
    from types import SimpleNamespace

    from tantis.brain.apply import Left
    from tantis.brain.declare import Declarations

    a = SimpleNamespace(left=Left(signed=["I certify."], named=["I certify."]))
    assert "I typed your name as the signature under one declaration" in Declarations.signed(a, "Submit")
    a.left.signed.append("I agree.")
    assert "I ticked 2 declarations" in Declarations.signed(a, "Submit")
