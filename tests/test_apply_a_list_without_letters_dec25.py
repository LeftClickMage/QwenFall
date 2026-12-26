"""25 December, 20:34 to 20:41, a real application: "No" was not found among five sentences, though the meaning was plain;
the list, which has only lines, got cmd+a, a sentence and delete; an answer with a slip in it did not match the choice that
stood there already; and a list left open passed for a page without an application. Everything here is made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_dec24 import Job, no_waiting  # noqa: F401
from test_sheet_dec22 import H, W, control, text

from qwenfall.brain import apply, forms

ASKS = "Have you previously participated in an internship program with the Harbor Authority?"
NEVER = "I have never participated in a Harbor Authority internship program"
CHOICES = ["Yes, in the summer of 2024", "Yes, in the summer of 2025", "Yes, in the summer of 2026", "Yes, before 2024", NEVER]


class Lines(Job):
    """Its question is a list that calls itself a box to type in. It takes a while to be read, and letters do nothing."""

    known = {k: v for k, v in Job.known.items()} | {ASKS.lower(): "No"}

    def __init__(self, slow=0, focus="AXStaticText", empty="\u200b", picked="", said=None, choices=CHOICES, **kw):
        self.slow, self.focus_role, self.empty, self.open, self.choices, self.keys = slow, focus, empty, False, choices, []
        self.was_open = kw.pop("was_open", False)
        super().__init__(extra=(ASKS,), **kw)
        if said:
            self.form_details[ASKS.lower()] = said
        self.values[ASKS] = picked
        self.open = self.was_open
        self.refresh()

    def client_focus(self):
        return {"role": self.focus_role if self.open else "AXComboBox"}

    def ask(self, label, y, role="AXTextField", **kw):
        if label != ASKS:
            return super().ask(label, y, role, **kw)
        return [text(label, 100, y - 22, 700, 16), control("AXComboBox", label, 100, y, 600, 30, value=self.values.get(label) or self.empty, required=True)]

    def page(self):
        lines = [text(n, 100, 440 + 30 * i, 600, 28) for i, n in enumerate(self.choices)] if self.open else []
        if self.open and self.was_open:
            return lines  # it hides all the rest
        return [*(el for el in super().page() if not self.open or el["role"] != "AXButton" or el["x"] > 900 or el["y"] < 400), *lines]

    asked = False  # the last press was at the question, so the keys go to it

    def pressed(self, hit):
        name = hit.get("title") or hit.get("value")
        self.asked = name == ASKS
        if name == ASKS:
            self.open = True
        elif name in self.choices:
            self.values[ASKS], self.open = name, False
        else:
            super().pressed(hit)

    def do(self, line):
        verb, _, rest = line.partition(" ")
        if self.open and verb == "click":
            x, y = (int(v) * s / 1000 for v, s in zip(rest.split()[:2], (W, H), strict=True))
            for i, n in enumerate(self.choices):
                if 100 <= x <= 700 and 440 + 30 * i <= y <= 468 + 30 * i:
                    self.did.append(line)
                    self.values[ASKS], self.open = n, False
                    return self.refresh()
        if self.open and verb == "type":
            self.keys.append(line)
            return None
        return super().do(line)

    async def go(self):
        for turn in range(1, 300):
            lines = await self._work_apply(self.frame, turn)
            for line in lines.split("\n"):
                if line.startswith("press"):
                    if self.open or self.asked:
                        self.keys.append(line)
                    if line == "press escape":
                        self.open = self.was_open = False
                        self.refresh()
                elif line.startswith(("answer", "say", "done")):
                    self.did.append(line)
                elif line and not line.startswith("scroll"):
                    self.do(line)
            if not lines or self._form is not None and self._form.stage == "over":
                break
        return next(x for x in self.did if x.startswith("answer"))


def slowly(monkeypatch, seconds):
    """Every look at the page takes so long."""
    at = [1000.0]
    monkeypatch.setattr(apply.time, "monotonic", lambda: at[0])
    read = apply.Application.read

    async def slow(self):
        at[0] += seconds
        return await read(self)

    monkeypatch.setattr(apply.Application, "read", slow)


@pytest.mark.parametrize("seconds", [0.05, 0.6, 0.9, 2.0])
def test_no_is_never_however_long_a_look_takes(monkeypatch, seconds):
    page = Lines()
    slowly(monkeypatch, seconds)
    asyncio.run(page.go())
    assert page.values[ASKS] == NEVER
    assert not any("cmd+a" in k or "delete" in k or k.startswith("type") for k in page.keys)


@pytest.mark.parametrize(("empty", "focus"), [("\u200b", "AXComboBox"), ("Select", "AXStaticText"), ("Select", "AXMenuItem")])
def test_a_list_of_lines_gets_no_text(empty, focus):
    """None of its lines is the answer: it is asked for, and nothing was typed into the list or deleted."""
    page = Lines(empty=empty, focus=focus, choices=["Red", "Green", "Blue"])
    said = asyncio.run(page.go())
    assert ASKS[:40] in said and not page.values[ASKS]
    assert not any("cmd+a" in k or "delete" in k or k.startswith("type") for k in page.keys), page.keys


def test_an_answer_with_a_slip_is_the_choice_that_is_there():
    page = Lines(picked=NEVER, said="I have never particpated in a harbor authority internship")
    asyncio.run(page.go())
    assert page.values[ASKS] == NEVER and not any("cmd+a" in k for k in page.keys)


def test_an_open_list_is_shut_and_the_application_goes_on():
    page = Lines(was_open=True)
    page.stage, page.filled = "form", True
    page.apply_left = apply.Left(job="Data Intern", company="Harbor Authority")
    said = asyncio.run(page.go())
    assert "no application on this page" not in said and page.keys.count("press escape") == 1 and page.values[ASKS] == NEVER


@pytest.mark.parametrize(
    ("said", "names", "at"),
    [
        ("I have never particpated in a harbor authority internship", CHOICES, 4),
        ("i have never participated in a harbour authorty internship program", CHOICES, 4),
        ("I am a curent employee", ["I am a current employee", "I am a former employee", "Neither"], 0),
        ("I am an undergraduate student", ["I am a graduate student", "Other"], None),
        ("I am a graduate student", ["I am an undergraduate student", "Other"], None),
        ("I have participated in a harbor authority internship", CHOICES, None),
        ("I am an employee of the city", ["I am an employer of the city", "No"], None),
        ("I worked there in 2024 as an inturn", ["I worked there in 2025 as an intern", "No"], None),
        ("I am authorised to work here", ["I am authorized to work here", "I am not authorized to work here"], 0),
        ("I require sponsorship now", ["I do not require sponsorship now", "Other"], None),
    ],
)
def test_a_slip_of_the_finger(said, names, at):
    assert forms.pick_option(said, names) == at


def test_a_page_with_a_button_is_no_open_list():
    app = apply.Application(SimpleNamespace(form_details={}, _windows=lambda: []), apply.Left(job="Data Intern"))
    lines = [text(n, 100, 300 + 30 * i, 600, 28) for i, n in enumerate(CHOICES)]
    page = lambda *more: apply.Page(SimpleNamespace(width=W, height=H), [*lines, *more], [], apply.Panel())  # noqa: E731
    assert app.open_list(page())
    assert not app.open_list(page(control("AXButton", "Close", 900, 200)))
