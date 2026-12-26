"""25 December, 00:30, a job page of Paycom: "Apply" was missed, as Simplify's panel opened and the page became narrower. In
the window that came up later, the browser told of no box at all (the site marks its forms aria-hidden), so "Everything is
filled in" was said over an open question, and "Create Account" was taken for the last button instead of "Continue To
Application". The forms of such a site are read from the picture (brain/sight.py). The company, the person and the mails
here are made up; the pages are drawn."""

import asyncio
import io
import time as clock
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from test_apply_dec24 import SAM
from test_sheet_dec22 import H, W, Site, control, text

from qwenfall import details
from qwenfall.brain import apply, forms, sight
from qwenfall.types import Frame

ASKS = ["Do you consent to receiving text communications related to your job", "application via SMS from CLEARWATER HOUSE, which may include", "automated messages, at the mobile number provided? See Terms of Use", "and Privacy Policy for more details.*"]
JOB, FORM = "https://www.jobs.example.net/portal/A1/jobs/7", "https://www.jobs.example.net/portal/A1/applications/9"
D = {"layer": "dialog"}


class Drawn:
    """A picture, and the words that text recognition finds in it."""

    def __init__(self, ground=255):
        self.im = Image.new("RGB", (W, H), (ground,) * 3)
        self.d, self.words, self.n = ImageDraw.Draw(self.im), [], 0

    def say(self, said, x, y, each=7, tall=12):
        """Letters as small upright strokes: they are ink, and nothing round or long."""
        self.n += 1
        for word in said.split(" "):
            for i in range(len(word)):
                self.d.rectangle([x + i * each, y + 2, x + i * each + 2, y + tall - 2], fill=(20, 20, 20))
            self.words.append(text(word, x - 2, y - 2, len(word) * each + 2, tall + 4) | {"n": self.n})
            x += (len(word) + 1) * each

    def frame(self, x, y, w, h):
        self.d.rounded_rectangle([x, y, x + w, y + h], 4, outline=(90, 90, 90), width=1)

    def named(self, name, value, x, y, w, h=48):
        """Its name stands in the empty box, and in the upper line of a full one."""
        self.frame(x, y, w, h)
        if value:
            self.d.rectangle([x + 9, y - 6, x + 14 + 6 * len(name), y + 6], fill=(255, 255, 255))
            self.say(name, x + 12, y - 5, each=6, tall=10)
            self.say(value, x + 12, y + 18)
        else:
            self.say(name, x + 12, y + 18)

    def ring(self, x, y, on, name):
        self.d.ellipse([x, y, x + 17, y + 17], outline=(60, 60, 60), width=2)
        if on:
            self.d.ellipse([x + 4, y + 4, x + 13, y + 13], fill=(20, 20, 20))
        self.say(name, x + 24, y + 3)

    def jpeg(self):
        out = io.BytesIO()
        self.im.save(out, "JPEG", quality=85)
        return out.getvalue()


class Hiding(Site):
    """The job page, the window that begins the application, the check of the mail address, the mailbox, and the form."""

    def __init__(self, answer="No", check=True, moves=True, blind=False, rows=None, sent_at="1:06 AM"):
        super().__init__("Apply to this internship with help from Simplify", None, None)
        self.cfg = SimpleNamespace(dry_run=False, guide=False, max_turns=5, max_seconds=60.0)
        self.form_details, self.apply_on, self.apply_left = dict(SAM), True, None
        if answer:
            self.form_details["may we send you text messages about your application?"] = answer
        self.stage, self.wide, self.check, self.texts, self.typed, self.focus, self.tab = "job", moves, check, "", "", "", ""
        self.verified, self.pressed_, self.filled, self.reads = False, [], False, 0
        self.rows = rows or [("Thu 9:14 PM", "111111"), (sent_at, "482913")]
        self.app_windows = lambda: [[0, 0, W, H]]
        self.whole_page, self.page_address = self.now, self.address
        if not blind:
            self.page_words = self.words_of
        self.refresh()

    async def now(self, _frame):
        return [el for el in self.shown if not el.get("hid")]

    async def address(self):
        return "https://outlook.cloud.microsoft/mail/" if self.tab else FORM if self.stage in ("form", "sent") else JOB

    async def words_of(self, _frame):
        self.reads += 1
        return self.words

    def refresh(self):
        self.draw = lambda _: []
        if not hasattr(self, "rows"):
            return
        pic, self.shown = Drawn(), []
        getattr(self, "at_" + (self.tab or self.stage))(pic, self.shown.append)
        self.words = pic.words
        if not self.tab:
            tabs = [control("AXButton", t, 1160 + 90 * i, 200, 84, 30) for i, t in enumerate(("Autofill", "Resume Score", "Profile"))]
            says = {"job": [text("Get Started", 1160, 300, 200, 20)], "sent": []}.get(self.stage) or (
                [text("Autofill complete!", 1160, 300, 200, 20), text("Required (5 of 5 filled)" if self.stage == "popup" else "Required (1 of 1 filled)", 1160, 330, 200, 20)] if self.filled else [control("AXButton", "\u26a1 Autofill This Page", 1160, 300, 260, 40)])
            if not self.wide:
                self.shown += [*tabs, *says]
        self.frame = Frame(pic.jpeg(), W, H, 1.0, seq=self.frame.seq + 1)

    # ---- the pages
    def at_job(self, pic, out):
        out(text("Data Intern", 100, 120, 300, 40))
        pic.say("Data Intern", 100, 130)
        out(control("AXButton", "Apply", 1290 if self.wide else 980, 130, 90, 36))

    def window(self, pic, out, head, x, y, w, h):
        pic.d.rectangle([0, 0, W, H], fill=(170, 170, 170))
        out(control("AXButton", "", 0, 78, 1150, 822))  # the shade over the page
        pic.d.rectangle([x, y, x + w, y + h], fill=(255, 255, 255))
        out(control("AXHeading", head, x + 100, y + 14, 200, 24, **D))
        pic.say(head, x + 110, y + 20)

    def at_popup(self, pic, out):
        self.window(pic, out, "Getting You Started", 400, 90, 500, 720)
        pic.say("A line of the page behind it", 40, 420)
        out(text("Save your application and track its status with an account.", 420, 140, 460, 20, **D))
        pic.say("Save your application and track its status with an account.", 420, 142)
        full = self.filled
        pic.named("Legal First Name *", "Sam" if full else "", 420, 190, 220)
        pic.named("Legal Last Name *", "Rivers" if full else "", 660, 190, 220)
        pic.named("Email Address *", "sam@example.com" if full else "", 420, 260, 460)
        pic.named("Primary Phone Number *", "+1 (555) 010-7788" if full else "", 420, 330, 460)
        for i, line in enumerate(ASKS):
            pic.say(line, 420, 400 + 20 * i, each=6)
        for name, x in (("Yes", 420), ("No", 500)):
            pic.ring(x, 490, self.texts == name, name)
            out(control("AXRadioButton", name, x, 490, 60, 18, hid=True))
        out(control("AXButton", "Continue To Application", 420, 560, 460, 34, **D))
        pic.d.rectangle([420, 560, 880, 594], fill=(10, 10, 10))
        out(text("Don't have an account yet?", 480, 640, 180, 18, **D))
        out(control("AXLink", "Create Account", 670, 640, 110, 18, **D))
        pic.say("Don't have an account yet? Create Account", 480, 642)

    def at_verify(self, pic, out):
        self.window(pic, out, "Verify Your Email", 450, 300, 460, 240)
        said = "To verify your email address, we will send a 6-digit code to the email address below."
        out(text(said, 470, 360, 420, 40, **D))
        pic.say(said[:44], 470, 362)
        out(control("AXButton", "Cancel", 680, 480, 80, 32, **D))
        out(control("AXButton", "Send Code", 780, 480, 100, 32, **D))
        pic.d.rectangle([780, 480, 880, 512], fill=(10, 10, 10))

    def at_code(self, pic, out):
        self.window(pic, out, "Verify Your Email", 450, 300, 460, 260)
        out(text("Enter the 6-digit code sent to sam@example.com .", 470, 350, 420, 20, **D))
        pic.say("Enter the 6-digit code sent to sam@example.com .", 470, 352)
        pic.named("Verification Code *", self.typed or " ", 470, 400, 420)
        out(control("AXTextField", "code box", 470, 400, 420, 48, hid=True))
        out(control("AXButton", "Submit Code", 780, 490, 110, 32, **D) | {"enabled": len(self.typed) == 6})

    def at_list(self, _pic, out):
        for i, (when, _) in enumerate(self.rows):
            out(control("AXRow", f"{'Unread ' if i else ''}Clearwater House Your verification code {when}", 200, 200 + 90 * (len(self.rows) - 1 - i), 380, 80))

    def at_mail(self, pic, out):
        self.at_list(pic, out)
        out(text(f"Your verification code is {self.read_}. It expires in 10 minutes.", 700, 300, 400, 20))

    def at_form(self, _pic, out):
        out(text("Data Intern", 100, 120, 300, 40))
        out(text("First Name", 100, 178, 300, 16))
        out(control("AXTextField", "First Name", 100, 200, 300, 30, value="Sam", required=True))
        out(control("AXButton", "Submit application", 100, 700, 200, 40))

    def at_sent(self, _pic, out):
        out(text("Thank you for applying!", 100, 200, 400, 40))

    # ---- what the presses do
    def do(self, line):
        self.did.append(line)
        verb, _, rest = line.partition(" ")
        if verb == "click":
            if self.wide:  # just now Simplify's panel opened, and the page became narrower
                self.wide = False
                self.refresh()
            x, y = (round(int(v) * s / 1000) for v, s in zip(rest.split()[:2], (W, H), strict=True))
            hit = next((el for el in self.shown if el["role"] not in ("AXStaticText", "AXHeading") and (el["title"] or el["w"] < 900) and el["x"] - 2 <= x <= el["x"] + el["w"] + 2 and el["y"] - 2 <= y <= el["y"] + el["h"] + 2), None)
            self.pressed_.append(hit["title"] if hit else "nothing")
            if hit:
                self.pressed(hit)
        elif verb == "type" and self.focus == "code":
            self.typed = rest.strip('"')
        elif verb == "open":
            self.tab = "list"
        elif line == "press cmd+w":
            self.tab = ""
        self.refresh()

    def pressed(self, hit):
        name = hit["title"]
        self.focus = "code" if name == "code box" else ""
        if name == "Apply":
            self.stage = "popup"
        elif "Autofill This Page" in name:
            self.filled = True
        elif name in ("Yes", "No"):
            self.texts = name
        elif name == "Continue To Application" and self.texts:
            self.stage, self.filled = ("verify", True) if self.check and not self.verified else ("form", False)
        elif name == "Send Code":
            self.stage = "code"
        elif "verification code" in name:
            self.tab, self.read_ = "mail", next(c for w, c in self.rows if w in name)
        elif name == "Submit Code" and self.typed == "482913":
            self.verified, self.stage, self.filled = True, "form", False
        elif name == "Submit application":
            self.stage = "sent"

    async def go(self):
        for turn in range(1, 300):
            lines = await self._work_apply(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line:
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break
        return next(x for x in self.did if x.startswith("answer"))


@pytest.fixture(autouse=True)
def at_one_in_the_night(monkeypatch):
    now = [clock.mktime((2026, 12, 25, 1, 5, 0, 0, 0, -1))]

    async def rest(self, seconds):
        now[0] += seconds
        await asyncio.sleep(0)

    def tick():
        now[0] += 0.01
        return now[0]

    monkeypatch.setattr(apply.Application, "rest", rest)
    monkeypatch.setattr(apply, "time", SimpleNamespace(monotonic=tick, time=tick, localtime=clock.localtime))


def test_the_whole_way_from_the_job_to_the_end():
    p = Hiding()
    said = asyncio.run(p.go())
    assert "is sent" in said and p.stage == "sent" and p.apply_sent
    assert p.pressed_[:2] == ["nothing", "Apply"] and "Create Account" not in p.pressed_ and "Cancel" not in p.pressed_
    assert p.texts == "No" and p.typed == "482913"
    ours = [n for n in p.pressed_ if n in ("Continue To Application", "Send Code", "Submit Code")]
    assert ours == ["Continue To Application", "Send Code", "Submit Code"]
    assert not any(line.startswith("type") and "Sam" in line for line in p.did)  # what stands in the boxes is left alone


def test_without_a_check_of_the_mail_address():
    p = Hiding(answer="Yes", check=False, moves=False)
    assert "is sent" in asyncio.run(p.go()) and p.texts == "Yes" and p.pressed_[0] == "Apply" and "Send Code" not in p.pressed_


def test_a_question_nobody_answered_is_asked_with_its_choices():
    p = Hiding(answer="")
    said = asyncio.run(p.go())
    assert p.stage == "popup" and not p.texts and "consent to receiving text communications" in said and "Yes / No" in said
    assert "Everything is filled in" not in said and "Continue To Application" not in p.pressed_
    asked = forms.to_ask(p._form)
    assert asked[0]["choices"] == ["Yes", "No"]
    # The answer goes into the file, and counts at the next company as well.
    assert details.topic_of(asked[0]["question"]) == details.topic_of(asked[0]["question"].replace("CLEARWATER HOUSE", "NORTHWIND")) == "texts"


def test_an_app_that_cannot_read_pictures_still_presses_the_right_button():
    """And it stops when that does nothing: it was pressed without end."""
    p = Hiding(blind=True)
    said = asyncio.run(p.go())
    assert 1 <= p.pressed_.count("Continue To Application") <= 3 and "Create Account" not in p.pressed_
    assert "does not go on" in said and "Everything is filled in" not in said


def test_a_code_from_yesterday_is_not_taken():
    p = Hiding(rows=[("Thu 9:14 PM", "111111")])
    said = asyncio.run(p.go())
    assert p.typed == "" and "sent" not in p.stage and ("has not come" in said or "code" in said)


@pytest.mark.parametrize(
    ("line", "fresh"),
    [("Unread Paycom Your verification code 1:05 AM", True), ("Unread Paycom Your verification code 1:07 AM", True), ("Paycom Your verification code 12:40 AM", False), ("Paycom Your verification code Thu 1:06 AM", False),
     ("Paycom Your verification code 12/24/2026", False), ("Paycom Your verification code Yesterday 1:06 AM", False), ("Paycom Your verification code", True), ("Paycom Your verification code 01:06", True)],
)  # fmt: skip
def test_only_a_mail_that_came_after_the_code_was_asked_for(line, fresh):
    app = apply.Application(SimpleNamespace(form_details={}, _log=lambda *_, **__: None))
    app.left.asked = clock.mktime((2026, 12, 25, 1, 5, 30, 0, 0, -1))
    page = apply.Page(SimpleNamespace(width=W, height=H), [], [], apply.Panel())
    assert app.came_after(control("AXRow", line, 200, 200), page) is fresh


@pytest.mark.parametrize(
    ("said", "long", "code"),
    [("Your verification code is 482913. It expires soon.", 6, "482913"), ("Use 482913 as your verification code.", 6, "482913"), ("Your code:\n\n482913", 6, "482913"), ("Call 212-555-0123 about your code", 6, ""),
     ("Order 20261225 and the code 4829", 4, "4829"), ("Your security code: AB12CD", 0, "AB12CD")],
)  # fmt: skip
def test_the_code_in_a_mail(said, long, code):
    app = apply.Application(SimpleNamespace(form_details={}, _log=lambda *_, **__: None))
    page = apply.Page(SimpleNamespace(width=W, height=H), [text(t, 700, 300 + 30 * i) for i, t in enumerate(said.split("\n")) if t], [], apply.Panel())
    assert app.code_in(page, long) == code


# ---------------------------------------------------------------- the picture
def read(pic, known=()):
    return sight.controls_of(pic.jpeg(), pic.words, list(known))


def fields(pic, known=()):
    return [(f.kind, f.label, f.value, f.required) for f in forms.read_fields(read(pic, known), W, H)]


def test_boxes_with_their_names_and_what_stands_in_them():
    pic = Drawn()
    pic.named("City *", "", 100, 200, 300)
    pic.named("State *", "New Jersey", 420, 200, 300)
    pic.say("Street", 100, 300)
    pic.frame(100, 322, 300, 40)
    pic.say("12 Elm Road", 112, 336)
    pic.say("Website", 100, 400)
    pic.frame(100, 422, 300, 40)
    assert fields(pic) == [("text", "City *", "", True), ("text", "State *", "New Jersey", True), ("text", "Street", "12 Elm Road", False), ("text", "Website", "", False)]


def test_an_empty_box_with_its_name_in_the_upper_line():
    """The box for the code, with the cursor in it."""
    pic = Drawn()
    pic.frame(470, 400, 420, 48)
    pic.d.rectangle([479, 394, 610, 406], fill=(255, 255, 255))
    pic.say("Verification Code *", 482, 395, each=6, tall=10)
    assert fields(pic) == [("text", "Verification Code *", "", True)]


def test_a_list_has_an_arrow_at_its_end():
    pic = Drawn()
    pic.named("Degree *", "", 100, 200, 300)
    pic.d.polygon([(376, 221), (388, 221), (382, 227)], fill=(60, 60, 60))
    assert fields(pic) == [("popup", "Degree *", "", True)]


def test_the_name_in_a_box_is_not_the_name_of_the_next():
    pic = Drawn()
    pic.named("City *", "", 100, 200, 300)
    pic.named("Why are you interested in this role?", "", 100, 262, 300, 90)
    assert [(k, n) for k, n, *_ in fields(pic)] == [("text", "City *"), ("text", "Why are you interested in this role?")]


def test_a_large_empty_box_and_a_pale_one():
    pic = Drawn()
    pic.say("Tell us about yourself", 100, 200)
    pic.d.rectangle([100, 222, 500, 330], outline=(228, 228, 228))
    pic.say("City *", 100, 350)
    pic.d.rectangle([100, 372, 500, 404], outline=(228, 228, 228))
    assert fields(pic) == [("text", "Tell us about yourself", "", False), ("text", "City *", "", True)]


def test_short_words_are_no_boxes_to_tick():
    """ "to" is as wide as it is high."""
    pic = Drawn()
    pic.say("Are you authorized", 100, 200)
    pic.d.rectangle([240, 199, 252, 211], outline=(20, 20, 20), width=2)
    pic.words.append(text("to", 239, 198, 15, 15) | {"n": 1})
    pic.n = 0
    pic.say("work here?", 262, 200)
    assert [el["role"] for el in read(pic)] == ["AXStaticText"]


def test_choices_in_rows_close_together():
    pic = Drawn()
    pic.say("Do you need a visa? *", 100, 200)
    for i, n in enumerate(("Yes", "No", "Later")):
        pic.ring(100, 218 + 20 * i, n == "No", n)
    assert fields(pic) == [("radio", "Do you need a visa? *", "No", True)]


def test_how_much_is_filled_in_stands_in_pieces():
    pieces = [text(t, 1249 + 40 * i, 347, 30, 15) for i, t in enumerate(("Required", "(", "5", " of ", "5", " filled)"))]
    assert apply.Panel(pieces).counts == (5, 5) and apply.Panel([text("Required (1 of 3 filled)", 1249, 347)]).counts == (1, 3)


def test_boxes_to_tick():
    pic = Drawn()
    for i, (on, name) in enumerate(((False, "I agree to the terms"), (True, "Send me updates"))):
        pic.d.rectangle([100, 200 + 40 * i, 116, 216 + 40 * i], outline=(60, 60, 60), width=2, fill=(40, 90, 200) if on else (255, 255, 255))
        pic.say(name, 126, 203 + 40 * i)
    assert fields(pic) == [("check", "I agree to the terms", "", False), ("check", "Send me updates", "1", False)]


def test_a_page_of_words_and_buttons_has_no_form_in_it():
    pic = Drawn()
    for i in range(12):
        pic.say("Explore external data resources and evaluate the effect of them on our models", 100, 100 + 20 * i)
    pic.frame(100, 400, 160, 36)
    pic.say("Learn more", 145, 411)
    pic.d.rectangle([50, 60, 1300, 700], outline=(180, 180, 180))
    assert fields(pic) == []


def test_what_accessibility_tells_is_not_told_twice():
    pic = Drawn()
    pic.named("City *", "Lakewood", 100, 200, 300)
    assert fields(pic, [control("AXTextField", "City", 100, 200, 300, 48, value="Lakewood")]) == []


@pytest.mark.parametrize(
    ("seen", "name"),
    [("-Email Address *-", "Email Address *"), ("Legal Last Name\u1ecb\u1eca\u1ecb", "Legal Last Name *"), ("- Primary Phone Number\u1ed3i", "Primary Phone Number *"), ("Legal First Name *", "Legal First Name *"), ("City", "City"), ("Phone (mobile)", "Phone (mobile)")],
)  # fmt: skip
def test_a_red_star_is_read_in_many_ways(seen, name):
    assert sight.named(seen) == name


@pytest.mark.parametrize(("name", "on"), [("Continue To Application", True), ("Continue to my application", True), ("Continue to application", True), ("Continue shopping", False), ("Continue with Google", False)])
def test_the_button_that_goes_on(name, on):
    assert (forms._ONWARDS.fullmatch(name) is not None) is on
