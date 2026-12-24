"""Questions as the page's own controls (brain/sheet.py), 22 December: radio buttons on a quiz page, boxes to type
in on a homework page, tiles. The pages are made up; no model runs."""

import asyncio
import math
import re
from types import SimpleNamespace

import pytest

from test_dec20_evening import Page

from qwenfall.brain import exam as ex
from qwenfall.brain import sheet as sh
from qwenfall.types import Frame

W, H = 1440, 900


def text(said, x, y, w=300, h=20, **kw):
    return dict(role="AXStaticText", value=said, x=x, y=y, w=w, h=h, **kw)


def control(role, title, x, y, w=120, h=30, **kw):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, enabled=True, **kw)


def quiz(n, top, asked, choices, on=None):
    out = [text(f"Question {n}", 80, top), text("(1 point)", 180, top), text(asked, 80, top + 30, 600)]
    for i, c in enumerate(choices):
        y = top + 60 + 36 * i
        out += [control("AXRadioButton", c, 90, y, 14, 14, value="1" if i == on else "0"), text(c, 112, y - 3, 200)]
    return out


BIOLOGY = [
    *quiz(1, 140, "Which organelle makes most of the ATP?", ["Nucleus", "Mitochondrion", "Ribosome"]),
    *quiz(2, 380, "What carries amino acids to the ribosome?", ["mRNA", "rRNA", "tRNA"], on=2),
]


def test_two_questions_on_one_page():
    one, two = sh.read_items(BIOLOGY, W, H)
    assert (one.number, one.kind, [c for c, _ in one.choices]) == (1, "one", ["Nucleus", "Mitochondrion", "Ribosome"])
    assert (two.number, two.picked) == (2, [2])
    assert "ATP" in one.text and "Nucleus" not in two.text and not one.pictured


def test_a_radio_button_without_a_name_takes_the_words_beside_it():
    page = [text("Which one is prime?", 80, 200)]
    for i, c in enumerate(["8", "9", "11"]):
        page += [control("AXRadioButton", "", 90, 240 + 40 * i, 14, 14, value="0"), text(c, 112, 238 + 40 * i, 20)]
    assert [c for c, _ in sh.read_items(page, W, H)[0].choices] == ["8", "9", "11"]


def test_boxes_to_type_in_and_a_power():
    page = [
        text("Question 3 of 4", 30, 110),
        text("For f(x) = 2x", 30, 200, 100, 20),
        text("2", 131, 196, 8, 13),
        text("- 3x + 1, find f(-2).", 142, 200, 160, 20),
        text("f(-2) =", 700, 200, 60),
        control("AXTextField", "", 770, 196, 120, 30, value=""),
        text("(Simplify your answer.)", 700, 236),
        control("AXButton", "Check answer", 1290, 850),
    ]
    (it,) = sh.read_items(page, W, H)
    assert it.kind == "fill" and len(it.boxes) == 1 and it.pictured and "2x^2 - 3x" in it.text and "[blank 1]" in it.text


def test_what_the_page_says_about_the_answer_is_not_the_question():
    """22 December: "Nice work! That is correct." under the blank made it look like a new question."""
    page = [text("Solve 2x = 8.", 30, 200), text("x =", 30, 240, 30), control("AXTextField", "", 70, 236, value="4")]
    (a,) = sh.read_items(page, W, H)
    (b,) = sh.read_items([*page, text("Nice work! That is correct.", 30, 290)], W, H)
    assert a.key == b.key and "Nice" not in b.text


def test_tiles_are_choices_and_the_buttons_of_the_page_are_not():
    page = [
        text("Which equation has the solution x = 6?", 60, 200, 400),
        *(control("AXButton", c, 60 + 190 * i, 260, 170, 50) for i, c in enumerate(["2x + 1 = 11", "4x - 9 = 15", "3x + 3 = 24"])),
        control("AXButton", "Submit", 60, 380),
    ]
    (it,) = sh.read_items(page, W, H)
    assert it.kind == "tiles" and len(it.choices) == 3
    assert not sh.read_items([text("Welcome", 60, 200), control("AXButton", "Products", 60, 260), control("AXButton", "Pricing", 260, 260)], W, H)


@pytest.mark.parametrize(
    "page",
    [
        [text("Email", 60, 200), control("AXTextField", "Email", 60, 230)],
        [control("AXTextField", "Search", 60, 230)],
        [text("Remember me", 90, 230), control("AXCheckBox", "Remember me", 60, 230, 14, 14)],
        [*(control("AXButton", x, 60, 200 + 60 * i) for i, x in enumerate("ABCD")), text("What is 2 + 2?", 60, 150)],
    ],
    ids=["a form", "a search field", "a box to tick", "lettered choices are exam.py's"],
)
def test_no_question(page):
    assert sh.read_items(page, W, H) == []


def test_a_choice_keeps_its_power():
    # 22 December: the choices "x2" and "3x2" went to the chat, and "the derivative of x 3".
    page = [text("What is the derivative of x", 51, 449, 183, 17), text("3", 234, 445, 7, 15), text("?", 242, 449, 8, 17)]
    for i, (name, big) in enumerate([("x2", "x"), ("3x2", "3x"), ("3x", "3x")]):
        y = 490 + 36 * i
        page += [control("AXRadioButton", name, 56, y, 13, 13, value="0"), text(big, 72, y - 1, 20, 17)]
        page += [text("2", 92, y - 5, 7, 15)] if name.endswith("2") else []
    (it,) = sh.read_items(page, W, H)
    assert "x^3" in it.text and [c for c, _ in it.choices] == ["x^2", "3x^2", "3x"]


def test_a_power_read_or_not_is_the_same_question():
    assert sh.Item("What is x^2 (1 point)?", "one", choices=[("2x", {}), ("x^(n-1)", {})]).key == sh.Item("What is x 2 (1 point)?", "one", choices=[("2x", {}), ("xn-1", {})]).key
    assert sh.Item("Slope?", "one", choices=[("-4", {})]).key != sh.Item("Slope?", "one", choices=[("4", {})]).key


def test_answers_are_read_by_kind():
    fill = sh.Item("x + y = 10 ([blank 1], [blank 2])", "fill", boxes=[{}, {}])
    one = sh.Item("Which?", "one", choices=[("a", {}), ("b", {}), ("c", {})])
    many = sh.Item("Which are even?", "many", choices=[("2", {}), ("3", {}), ("4", {})])
    said = "Let me see.\nANSWER 1: 7 | 3\nWHY 1: Added.\nANSWER 2: B) b\nANSWER 3: A, C\nWHY 3: Both even."
    got = sh.read_answers(said, [fill, one, many])
    assert got == {0: (["7", "3"], "Added."), 1: (["B"], ""), 2: (["A", "C"], "Both even.")}
    assert sh.read_answers("ANSWER 1: (7, 3)", [fill])[0][0] == ["7", "3"]
    assert sh.read_answers("ANSWER 1: 7", [fill]) == {} and sh.read_answers("ANSWER 1: D", [one]) == {}
    assert sh.read_answers("ANSWER 1: MORE", [one])[0][0] == ["MORE"]
    x = sh.Item("Solve. x = [blank 1]", "fill", boxes=[{}])
    assert sh.read_answers("ANSWER 1: x = \u22123", [x])[0][0] == ["-3"]


class Site(Page):
    """A page that does what is clicked and typed: `draw(self)` lists its controls."""

    def __init__(self, task, draw, right):
        super().__init__(task)
        self.draw, self.right, self.focus = draw, right, None
        self.exam_left, self.solver, self._reading, self.app_windows = None, None, None, None
        self.did, self.n, self.values, self.sent, self._ran, self.refuses = [], 1, {}, [], [], ""

        async def wait_for(*_):
            return None

        self.ring.wait_for = wait_for
        self.refresh()

    def refresh(self):
        self.shown = self.draw(self)
        self.frame = Frame(b"%d" % (self.frame.seq + 1), W, H, 1.0, seq=self.frame.seq + 1)

    def do(self, line):
        self.did.append(line)
        verb, _, rest = line.partition(" ")
        if verb == "click":
            x, y = (round(int(v) * s / 1000) for v, s in zip(rest.split()[:2], (W, H), strict=True))
            hit = next(el for el in self.shown if el["role"] != "AXStaticText" and el["x"] - 2 <= x <= el["x"] + el["w"] + 2 and el["y"] - 2 <= y <= el["y"] + el["h"] + 2)
            self.pressed(hit)
        elif verb == "type":
            self.values[self.focus] = rest.strip('"')
        self.refresh()

    async def work(self, turns=40):
        for turn in range(1, turns):
            lines = await self._work_sheet(self.frame, turn)
            if not lines:
                break
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif self.refuses and re.search(self.refuses, line):
                    self.refuses = ""
                    break  # an error ends the lines that came with it
                else:
                    self._ran.append(SimpleNamespace(as_written=line, verb=line.split()[0], args={}))
                    self.do(line)
            if self._sheet.stage == "over":
                break
        return self._sheet


@pytest.fixture
def solved(monkeypatch):
    asked = []

    async def solve(provider, items, shot, wrong="", harder=False):
        asked.append(wrong)
        return {i: (page.right(it, wrong), "because") for i, it in enumerate(items)}

    page = None
    monkeypatch.setattr(sh, "solve", solve)
    monkeypatch.setattr("qwenfall.brain.steps.same_picture", lambda a, b, *_: a.jpeg == b.jpeg)
    monkeypatch.setattr(ex, "moved", lambda a, b, area=None: a.jpeg != b.jpeg)

    def use(p):
        nonlocal page
        page = p
        return p

    use.asked = asked
    return use


HOMEWORK = {1: ("Solve 5x - 7 = 18.", "5"), 2: ("Solve 2x = 9.", "9/2"), 3: ("Solve x + 1 = 4.", "3")}


def homework(p):
    """One question at a time: Check answer, a word about it, Next question."""
    if p.n > 3:
        return [text("Homework complete", 60, 200)]
    asked, right = HOMEWORK[p.n]
    out = [text(f"Question {p.n} of 3", 30, 120), text(asked, 30, 200), text("x =", 700, 200, 30), control("AXTextField", "", 740, 196, value=p.values.get("box", ""))]
    out.append(control("AXButton", "Check answer", 1290, 850))
    if p.sent and p.sent[-1] == "open":
        good = p.values.get("box") == right
        out += [text("Well done! Your answer is correct." if good else "That is not correct. Please try again.", 500, 400, layer="dialog"), control("AXButton", "Next question" if good else "Try again", 500, 460, layer="dialog")]
    return out


class Homework(Site):
    log = ()

    def pressed(self, hit):
        name = hit["title"]
        if hit["role"] == "AXTextField":
            self.focus = "box"
        elif name == "Check answer":
            self.log = (*self.log, (self.n, self.values.get("box")))
            self.sent.append("open")
        else:
            self.sent.append("shut")
            self.values.clear()
            self.n += name == "Next question"


def test_homework_with_boxes_goes_on_to_the_end(solved):
    p = solved(Homework("Do this whole homework and check every answer", homework, lambda it, wrong: [next(a for q, a in HOMEWORK.values() if q in it.text)]))
    w = asyncio.run(p.work())
    assert p.log == ((1, "5"), (2, "9/2"), (3, "3"))
    assert [d[1:4] for d in w.exam.done] == [("5", "", "right"), ("9/2", "", "right"), ("3", "", "right")]


def test_a_wrong_answer_is_tried_once_more_with_a_word_about_it(solved):
    p = solved(Homework("Solve this question and check the answer", homework, lambda it, wrong: ["5" if wrong else "4"]))
    w = asyncio.run(p.work())
    assert p.log == ((1, "4"), (1, "5")) and [d[1] for d in w.exam.done] == ["5"]
    assert '"4"' in solved.asked[1]


def test_without_submitting_the_whole_quiz_stays_unsent(solved):
    def draw(p):
        return [
            *quiz(1, 140, "Which organelle makes most of the ATP?", ["Nucleus", "Mitochondrion", "Ribosome"], p.values.get(1)),
            *quiz(2, 380, "What carries amino acids to the ribosome?", ["mRNA", "rRNA", "tRNA"], p.values.get(2)),
            control("AXButton", "Submit Quiz", 60, 850),
        ]

    class Quiz(Site):
        def pressed(self, hit):
            assert hit["role"] == "AXRadioButton"  # never the button
            n = 1 if hit["y"] < 380 else 2
            self.values[n] = (hit["y"] - (200 if n == 1 else 440)) // 36

    p = solved(Quiz("Answer all the questions in this quiz, but don't submit it", draw, lambda it, wrong: ["B" if "ATP" in it.text else "C"]))
    w = asyncio.run(p.work())
    assert p.values == {1: 1, 2: 2} and len(w.exam.done) == 2 and w.exam.count == math.inf and not w.exam.submits


def test_blanks_with_a_list_to_choose_from(solved):
    """The list is opened to see what there is, closed, and opened again for the answer."""
    lists = {"slope": ["\u22124", "4", "9"], "graph": ["rises", "falls"]}

    def draw(p):
        def blank(k, x):
            return control("AXPopUpButton", p.values.get(k, "Select"), x, 194, 110)

        out = [text("Question 1 of 1", 30, 120), text("For y = \u22124x + 9, the slope is", 30, 200, 250), blank("slope", 290), text("and the graph", 420, 200, 100)]
        out += [blank("graph", 530), text("from left to right.", 660, 200, 140)]
        if p.focus:
            x = 290 if p.focus == "slope" else 530
            out += [text(c, x + 8, 236 + 30 * i, 80, layer="menu") for i, c in enumerate(lists[p.focus])]
        return out

    class Lists(Site):
        opened = 0

        def do(self, line):
            if line == "press escape":
                self.focus = None
            elif line.startswith("click") and self.focus:
                y = round(int(line.split()[2]) * H / 1000)
                self.values[self.focus], self.focus = lists[self.focus][(y - 236) // 30], None
            else:
                return super().do(line)
            return self.refresh()

        def pressed(self, hit):
            self.opened += 1
            self.focus = "slope" if hit["x"] == 290 else "graph"

    def right(it, wrong):
        assert it.lists == {0: lists["slope"], 1: lists["graph"]}
        return ["\u22124", "falls"]

    p = solved(Lists("Solve this question and select the answers, don't submit", draw, right))
    w = asyncio.run(p.work())
    assert p.values == {"slope": "\u22124", "graph": "falls"} and p.opened == 4, p.did
    assert [d[:4] for d in w.exam.done] == [(1, "\u22124 and falls", "", "")]


def test_only_the_questions_they_named(solved):
    def draw(p):
        return [el for n in range(1, 4) for el in quiz(n, 100 + 220 * (n - 1), f"What is {n} + {n}?", ["1", str(2 * n), "9"], p.values.get(n))]

    class Quiz(Site):
        def pressed(self, hit):
            n = (hit["y"] - 100) // 220 + 1
            self.values[n] = (hit["y"] - 220 * (n - 1) - 160) // 36

    p = solved(Quiz("Do questions 2 and 9 for me", draw, lambda it, wrong: ["B"]))
    w = asyncio.run(p.work())
    assert p.values == {2: 1} and [d[0] for d in w.exam.done] == [2]
    assert "did not find question 9" in " ".join(p.did)


def test_an_answer_for_a_list_is_one_of_its_lines():
    it = sh.Item("-7 [blank 1] -3", "fill", boxes=[{}], lists={0: ["<", ">", "="]})
    assert "blank 1 has to be one of: < / > / =" in sh.written([it])
    assert sh.read_answers("ANSWER 1: <", [it]) == {0: (["<"], "")}
    assert sh.read_answers("ANSWER 1: B", [it]) == {0: ([">"], "")}
    assert sh.read_answers("ANSWER 1: less than", [it]) == {}
    trig, comma = sh.Item("It is the [blank 1].", "fill", boxes=[{}], lists={0: ["secant", "cosecant"]}), sh.Item("Cold [blank 1] we left.", "fill", boxes=[{}], lists={0: [",", ";"]})
    assert sh.read_answers("ANSWER 1: B) cosecant\nANSWER 2: A) ,", [trig, comma]) == {0: (["cosecant"], ""), 1: ([","], "")}


def test_the_report_has_every_answer():
    e = ex.Exam(2, True)
    e.done = [(1, "5", "", "right", "Add 7."), (None, "?", "", "", "I could not solve this one.")]
    said = ex.report(e)
    assert re.search(r"Question 1: 5\. Correct\.", said) and "Question 2: ?" in said


def test_a_blank_inside_a_sentence_is_a_question_and_a_named_field_is_not():
    sentence = [text("The force falls with the square of the", 60, 200, 300), control("AXTextField", "", 370, 196), text("between them.", 60, 230, 100)]
    (it,) = sh.read_items(sentence, W, H)
    assert it.kind == "fill" and it.text.endswith("the square of the [blank 1] between them.")
    for label in ("Full name as it appears on your passport", "Email address"):
        assert sh.read_items([text(label, 60, 200, 300), control("AXTextField", "", 370, 196)], W, H) == []
    assert sh.read_items([text("Email address", 60, 200, 300), control("AXTextField", "", 60, 230), text("we never share it.", 60, 264)], W, H) == []


def tiles(n, top, asked, names):
    return [text(f"Question {n}", 80, top), text(asked, 80, top + 30, 600), *(control("AXButton", c, 90 + 150 * i, top + 70, 62, 50) for i, c in enumerate(names))]


def test_tiles_with_digits_are_choices_and_the_pages_of_a_quiz_are_not():
    (it,) = sh.read_items(tiles(1, 200, "What is the exact value of tan(45 degrees)?", ["0", "1/2", "1"]), W, H)
    assert it.kind == "tiles" and [c for c, _ in it.choices] == ["0", "1/2", "1"]
    pages = [text("Choose a page.", 80, 300), *(control("AXButton", str(i + 1), 90 + 50 * i, 340, 36, 36) for i in range(4))]
    assert sh.read_items(pages, W, H) == []


class Mixed(Site):
    """A list in question 1, tiles in question 2, then the button for the whole quiz."""

    def pressed(self, hit):
        if hit["title"] == "Submit Quiz":
            self.sent.append(dict(self.values))
        elif hit["role"] == "AXPopUpButton":
            self.focus = "list"
        else:
            self.values["tile"] = hit["title"]

    def do(self, line):
        if line == "press escape":
            self.focus = None
        elif line.startswith("click") and self.focus:
            self.values["list"], self.focus = ["sine", "cosecant"][(round(int(line.split()[2]) * H / 1000) - 236) // 30], None
        else:
            return super().do(line)
        return self.refresh()


def mixed(p):
    out = [text("Question 1", 80, 150), text("The reciprocal of the sine is called the", 80, 200, 290), control("AXPopUpButton", p.values.get("list", "Select"), 380, 194, 110)]
    out += tiles(2, 380, "What is the exact value of tan(45 degrees)?", ["0", "1/2", "1"])
    out += p.extra + [control("AXButton", "Submit Quiz", 60, 820)]
    if p.focus:
        out += [text(c, 388, 236 + 30 * i, 80, layer="menu") for i, c in enumerate(["sine", "cosecant"])]
    return [] if p.sent else out


def test_a_click_on_a_tile_that_was_refused_is_made_again(solved):
    """22 December: "stale_target" on the one click, a tile does not say that it is selected, and it was reported as answered."""
    Mixed.extra = []
    p = solved(Mixed("Do this whole quiz and submit it", mixed, lambda it, wrong: ["C"] if it.kind == "tiles" else ["cosecant"]))
    p.refuses = r'^click .*"1"$'
    asyncio.run(p.work())
    assert p.refuses == "" and p.sent == [{"list": "cosecant", "tile": "1"}]


def mixed_quiz(solved, right=None, extra=()):
    Mixed.extra = list(extra)
    p = solved(Mixed("Do this whole quiz and submit it", mixed, right or (lambda it, wrong: ["C"] if it.kind == "tiles" else ["cosecant"])))
    asyncio.run(p.work())
    return p


def test_tiles_after_a_list_are_clicked_before_the_quiz_goes_in(solved):
    """22 December: once a list had its answer, the tiles below it counted as answered without a click."""
    assert mixed_quiz(solved).sent == [{"list": "cosecant", "tile": "1"}]


def test_a_quiz_with_a_hole_is_not_submitted(solved):
    p = mixed_quiz(solved, extra=[text("Question 3", 80, 560), text("Drag the words to the right places.", 80, 600)])
    assert p.sent == [] and "I did not submit: Question 3 still needs an answer." in " ".join(p.did)
    p = mixed_quiz(solved, right=lambda it, wrong: ["MORE"] if it.kind == "tiles" else ["cosecant"])
    assert p.sent == [] and "did not submit" in " ".join(p.did)


def test_an_answer_of_the_user_s_own_is_no_hole(solved):
    theirs = quiz(3, 520, "What carries amino acids?", ["mRNA", "tRNA"], on=1)
    assert len(mixed_quiz(solved, extra=theirs).sent) == 1


def test_a_question_whose_first_line_went_off_the_screen_is_no_new_one(solved):
    """22 December: solved again after the last scroll, "Question 6" in a report on five."""
    asked = ("A box of 3 kg is pushed with a force of 15 N", "and the magnitude of its acceleration is")
    p = solved(Site("Do this whole quiz, don't submit", lambda p: [], lambda it, wrong: ["5"]))
    p._sheet = sh.Sheet(ex.Exam(math.inf, False), many=True)

    def page(top):
        rows = [text("Question 3", 80, top), text(asked[0], 80, top + 30, 500), text(asked[1], 80, top + 60, 300), control("AXTextField", "", 390, top + 56)]
        return [el for el in rows if el["y"] >= 100]

    p.draw = lambda p: page(300)
    p.refresh()
    (first,), _ = asyncio.run(p._items_now(p.frame, fresh=True))
    p._sheet.finished.add(first.key)
    p.draw = lambda p: page(60)  # its number and first line are gone
    p.refresh()
    (again,), _ = asyncio.run(p._items_now(p.frame, fresh=True))
    assert not again.number and again.key == first.key


class Asks(Mixed):
    """After "Submit Quiz" the page asks once more."""

    says = "Are you sure you want to submit?"

    def pressed(self, hit):
        if hit.get("layer") == "dialog":
            self.sent.append(hit["title"])
        elif hit["title"] == "Submit Quiz":
            self.values["asks"] = True
        else:
            super().pressed(hit)


def asks(p):
    out = mixed(p)
    if p.values.get("asks") and not p.sent:
        out += [text(p.says, 500, 300, layer="dialog"), control("AXButton", "Cancel", 500, 360, layer="dialog"), control("AXButton", "Submit Quiz", 640, 360, layer="dialog")]
    return out


@pytest.mark.parametrize(("says", "sent"), [("Are you sure you want to submit?", ["Submit Quiz"]), ("You have 1 unanswered question. Submit?", [])])
def test_the_page_asks_before_it_takes_the_quiz(solved, says, sent):
    Asks.extra, Asks.says = [], says
    p = solved(Asks("Do this whole quiz and submit it", asks, lambda it, wrong: ["C"] if it.kind == "tiles" else ["cosecant"]))
    asyncio.run(p.work())
    assert p.sent == sent and ("did not submit" in " ".join(p.did)) is not bool(sent)


def test_a_page_with_one_try_goes_on_after_a_wrong_answer(solved):
    def draw(p):
        if p.n > 2:
            return [text("All done", 60, 200)]
        out = [text(f"{p.n}.", 60, 150, 20), text(f"What is {p.n} + 4?", 60, 200), control("AXTextField", "", 60, 240, value=p.values.get("box", ""))]
        checked = p.sent and p.sent[-1] == "open"
        return out + ([text("Sorry, incorrect.", 60, 300)] if checked else []) + [control("AXButton", "Next question" if checked else "Check answer", 60, 340)]

    p = solved(Homework("Do every question in this assignment and check each one", draw, lambda it, wrong: ["7"]))
    w = asyncio.run(p.work())
    assert p.log == ((1, "7"), (2, "7")) and [d[3] for d in w.exam.done] == ["wrong", "wrong"]


def test_the_words_of_an_answer_are_surer_than_its_letter():
    it = sh.Item("What is the mass?", "one", choices=[("22.0 g", {}), ("44.0 g", {}), ("22.0 moles", {})])
    assert sh.read_answers("WHY 1: 0.5 x 44 = 22 g\nANSWER 1: B) 22.0 g", [it])[0][0] == ["A"]
    assert sh.read_answers("ANSWER 1: B) 44.0 g", [it])[0][0] == ["B"] and sh.read_answers("ANSWER 1: c", [it])[0][0] == ["C"]
    many = sh.Item("Pick all that apply", "many", choices=[(c, {}) for c in ("A cell", "Not a cell", "Both", "None")])
    assert sh.read_answers("ANSWER 1: B) Not a cell, D) None", [many])[0][0] == ["B", "D"] and sh.read_answers("ANSWER 1: A and C", [many])[0][0] == ["A", "C"]


@pytest.mark.parametrize(
    ("said", "asked", "typed"),
    [("yield strength", "This is called the [blank 1] strength.", "yield"), ("x^2 + C", "The answer is x^2 + [blank 1].", "C"), ("introductory clause", "a [blank 1] clause.", "introductory"),
     ("the cell wall", "It is outside of [blank 1].", "the cell wall"), ("5", "It weighs [blank 1] kg.", "5"), ("New York", "The city of [blank 1] is large.", "New York")],
)  # fmt: skip
def test_what_is_printed_beside_the_blank_is_not_typed_again(said, asked, typed):
    assert sh.read_answers(f"ANSWER 1: {said}", [sh.Item(asked, "fill", boxes=[{}])])[0][0] == [typed]


def test_an_answer_that_is_called_right_or_left():
    """22 December: "right" (a right triangle) was picked from a list with the right mouse button."""
    from qwenfall.commands import parse_line, tidy_click

    for name in ("right", "Left", "middle", "x2"):
        cmd = parse_line(tidy_click(f'click 740 775 "{name}"'))
        assert (cmd.args["button"], cmd.args["count"], cmd.args["name"]) == ("left", 1, name)
    assert parse_line(tidy_click("click 740 775 right")).args["button"] == "right"
    assert parse_line(tidy_click("click 740 775 left|right|middle x2")).args["count"] == 2


def test_a_chat_beside_the_page_is_no_part_of_the_question():
    """22 December: "Gemini Hello! What can I help with?" became the end of the last question."""
    from qwenfall.brain.sheet import without_chat

    def el(role, x, y, w, **more):
        return {"role": role, "x": x, "y": y, "w": w, "h": 20, **more}

    quiz = [el("AXStaticText", 60, 200, 600, value="The slope is"), el("AXTextField", 700, 200, 80, label="Answer")]
    chat = [el("AXStaticText", 960, 120, 300, value="Hello! What can I help with?"), el("AXTextArea", 950, 820, 380, placeholder="Ask Gemini"), el("AXButton", 1350, 830, 40, title="Send message")]
    assert without_chat(quiz + chat, 1440) == [*quiz, chat[1]]
    assert without_chat(quiz, 1440) == quiz
    alone = [el("AXTextArea", 200, 820, 1000, placeholder="Ask Gemini"), *quiz]  # the chat's own page
    assert without_chat(alone, 1440) == alone


def test_submit_each_one_after_it_stopped():
    from qwenfall.server.session import _SUBMIT_EACH

    for said in ("submit each one", "ok submit each one", "yes, submit them", "go ahead and submit every answer", "press submit after each one", "check each one as you go", "submit it"):
        assert _SUBMIT_EACH.fullmatch(said), said
    for said in ("don't submit", "submit my application", "submit the essay to Canvas", "check my email", "what is the submit button"):
        assert not _SUBMIT_EACH.fullmatch(said), said


def test_a_question_that_the_app_cut_off_is_read_in_full(solved):
    """22 December: the app lists 120 characters of a text, and "... is placed exactly at the [blank 1] N." got "center"."""
    whole = "A uniform beam of length 4 m is supported at both ends. If a single load of 100 N is placed exactly at the center, the reaction force at each support is"
    shown = []

    def draw(p):
        out = [text("Question 1", 80, 150), text(whole[:120], 80, 200, 700, 40), control("AXTextField", "", 80, 244, value=p.values.get("box", "")), text("N.", 210, 250, 20)]
        return [] if p.sent else out

    def right(it, wrong):
        shown.append(it.text)
        return ["50"]

    class Beam(Site):
        def pressed(self, hit):
            self.focus = "box"

    p = solved(Beam("Do this whole quiz, don't submit it", draw, right))

    async def page_text():
        return ["Question 1", whole, "N."], []

    p.page_text, p._whole_texts, p._whole_tries = page_text, {}, {}
    asyncio.run(p.work())
    assert "the reaction force at each support is [blank 1] N." in shown[0]
    assert p.values == {"box": "50"}


def test_two_texts_that_begin_alike_are_left_as_they_are():
    a, b = "x" * 120 + " sin", "x" * 120 + " cos"

    async def page_text():
        return [a, b], []

    p = Site("", lambda p: [], None)
    p.page_text, p._whole_texts, p._whole_tries = page_text, {}, {}
    el = text(a[:120], 0, 200)
    assert asyncio.run(p._whole([el])) == [el]


def test_an_answer_is_typed_with_the_keys_of_a_keyboard():
    x = sh.Item("The limiting reactant is [blank 1] .", "fill", boxes=[{}])
    for said, typed in {"O\u2082": "O2", "x\u00b2 + 1": "x^2 + 1", "x\u207b\u00b9": "x^-1", "\u00bd": "1/2", "2\u00bd": "2 1/2", "3\u221a2": "3sqrt(2)", "mRNA": "mRNA"}.items():
        assert sh.read_answers(f"ANSWER 1: {said}", [x])[0][0] == [typed]


def test_a_long_question_of_a_form_is_read_in_full():
    from qwenfall.brain.steps import CUT_AT

    whole = "Will you now, or at any time in the future, require sponsorship from the company to work in the United States, for example an H-1B visa?"
    assert len(whole) > CUT_AT

    async def page_text():
        return ["Yes", whole], ["No"]

    p = Site("", lambda p: [], None)
    p.page_text, p._whole_texts, p._whole_tries = page_text, {}, {}
    assert asyncio.run(p._whole([text(whole[:120], 0, 200)]))[0]["value"] == whole


def test_a_numbered_question_without_an_asking_word_is_read():
    """22 December: "5." and "Express log(x^2) as a single term" was passed over, and the quiz went in without it."""
    page = [text("5.", 80, 200), text("Express the expression log(x^2) as a single term.", 80, 240, 400)]
    page += [control("AXButton", c, 80 + 130 * i, 290, 110) for i, c in enumerate(["log(2x)", "log 5", "Flagella", "Checks and balances"])]
    page += [control("AXButton", c, 80 + 130 * i, 600, 110) for i, c in enumerate(["Check answer", "Finish", "Log in"])]
    (it,) = sh.read_items(page, W, H)
    assert it.number == 5 and [c for c, _ in it.choices] == ["log(2x)", "log 5", "Flagella", "Checks and balances"]
    header = [text("Question 3 of 5", 80, 200), control("AXButton", "Highlight", 300, 200), control("AXButton", "Text to speech", 420, 200)]
    assert sh.read_items(header, W, H) == []


def test_a_bare_number_that_was_not_answered_keeps_the_quiz_back(solved):
    def draw(p):
        out = [e if e.get("value") != "Question 1" else text("1.", 80, 150) for e in mixed(p)]
        return [e if e.get("value") != "Question 2" else text("2.", 80, 380) for e in out]

    for extra, sent in (([text("3.", 80, 560), text("Drag the words to the right places.", 80, 600)], False), ([text("3.", 400, 560), text("a step of the working", 430, 560)], True)):
        Mixed.extra = extra
        p = solved(Mixed("Do this whole quiz and submit it", draw, lambda it, wrong: ["C"] if it.kind == "tiles" else ["cosecant"]))
        asyncio.run(p.work())
        assert bool(p.sent) is sent, extra
        assert sent or "Question 3 still needs an answer" in " ".join(p.did)


def test_a_question_of_two_lines_with_a_list_in_the_second_is_read():
    """22 December: the middle of the two lines lay on the list, and the question passed for the words of the list."""
    asked = "The program to provide relief and reform during the Great Depression was known as the"
    page = [text("4.", 361, 379), {**text(asked, 361, 414, 706), "h": 48}, control("AXPopUpButton", "Choose...", 687, 433, 130), text(".", 817, 443, 6)]
    (it,) = sh.read_items(page, W, H)
    assert it.number == 4 and it.text.startswith("4. The program") and "[blank 1]" in it.text


def test_a_question_that_was_passed_over_is_named(solved):
    Mixed.extra = [text("Question 3", 80, 560), text("Drag the words to the right places.", 80, 600)]
    p = solved(Mixed("Do this whole quiz and don't submit it", mixed, lambda it, wrong: ["C"] if it.kind == "tiles" else ["cosecant"]))
    asyncio.run(p.work())
    assert p.sent == [] and "Question 3 still needs an answer." in " ".join(p.did)
