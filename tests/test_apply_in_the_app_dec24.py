"""24 December, 11:33: the first application in the real app. The app shows answers (it "draws"), which the test client
does not: the path of the resume was shown as an answer instead of typed, and the window for files stayed open with the
path that was last typed there. The people and the files here are made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_dec24 import SAM, no_waiting  # noqa: F401
from test_brain import _live
from test_server import as_brain_host
from test_sheet_dec22 import H, W, control, text

from qwenfall.brain import apply
from qwenfall.server.session import Session
from qwenfall.types import Frame

SAID = "Apply to this application with simplify."
PATH = "/Users/Shared/Downloads/Sam_Rivers_Mechanical_Engineering - 12"
ESSAY = "I like to build things that other people use every day, and I would like to do that with you."


@pytest.mark.parametrize("said", [SAID, "Apply to this internship with help from Simplify", "Tell Simplify to apply for this."])
def test_what_the_script_types_is_typed(monkeypatch, said):
    as_brain_host(monkeypatch, "macos")
    lines = [f'type "{PATH} {"x" * 12}"', f'type "{ESSAY}"', f'type "{ESSAY} And more."']  # the third begins like the second

    async def run(self):
        for line in lines:
            await self.do(line)
        raise apply.Ended("Your application is sent.", "The application is sent", sent=True)

    monkeypatch.setattr(apply.Application, "run", run)
    brain, provider, _, _ = _live('done "x"\n', early_done_threshold=None, verify_done=False, platform="macos", coordinate_space="norm1000", draw=True, max_seconds=60)
    provider.brief, brain.frontmost_app, brain.apply_on, brain.form_details = True, lambda: "Safari", True, dict(SAM)
    brain._leads = lambda: True
    execute, ran = brain.executor.execute, []

    async def does(cmd, frame):
        ran.append(cmd.raw)
        old = brain.ring.newest()
        brain.ring.push(Frame(old.jpeg, old.width, old.height, brain.clock.now(), changed=True), seq=old.seq + 1)
        return await execute(cmd, frame)

    brain.executor.execute = does
    result = asyncio.run(brain.run(said))
    assert [r for r in ran if r.startswith("type")] == lines
    assert result.status == "done" and brain.apply_sent and brain.answer == "Your application is sent."


class Files:
    """The browser's window for files. Its line for a path comes up with the one that was typed there last."""

    OLD = "/private/tmp/resumes/Other_Person_Mechanical_Engineering - 12"

    def __init__(self, path, takes):
        self.path, self.takes, self.line, self.window, self.chosen, self.did = path, takes, None, False, None, []

    def controls(self):
        out = [control("AXButton", "Attach", 100, 400)]
        if self.chosen:
            out.append(text(self.chosen, 100, 440, 300, 16))
        if self.window:
            out += [control("AXButton", "Cancel", 600, 700, layer="dialog"), control("AXButton", "Open", 700, 700, layer="dialog") | {"enabled": False}]
        if self.line is not None:
            out.append(dict(role="AXTextField", id="PathTextField", value=self.line[:120], x=400, y=300, w=300, h=24, layer="sheet"))
            out.append(text(self.line.rsplit("/", 1)[-1] + "/22.pdf", 400, 340, 300, 16) | {"layer": "sheet"})
        return out

    async def do(self, *lines):
        for line in lines:
            self.did.append(line)
            if line.startswith("click"):
                self.window = True
            elif line == "press cmd+shift+g":
                self.line = self.OLD
            elif line.startswith("type") and self.takes > 0:
                self.takes -= 1
                if self.takes == 0:
                    self.line = line[6:-1]
            elif line == "press return" and self.line is not None:
                self.chosen, self.line, self.window = self.line.rsplit("/", 1)[-1] + ":22.pdf", None, False
            elif line == "press escape":
                if self.line is not None:
                    self.line = None
                else:
                    self.window = False


def attach(files):
    b = SimpleNamespace(form_details=SAM, _log=lambda *a, **kw: None, _click=lambda x, y, frame, name: f'click {x} {y} left "{name}"')
    s = apply.Application(b, apply.Left())
    frame = SimpleNamespace(width=W, height=H)

    async def read(*_a, **_kw):
        return apply.Page(frame, files.controls(), [], apply.Panel(), "https://jobs.example.com/")

    s.read, s.do, s.frame = read, files.do, lambda: frame
    return asyncio.run(s.attach(control("AXButton", "Attach", 100, 400), files.path))


@pytest.mark.parametrize("takes", [1, 2])
def test_the_resume_is_attached_whatever_the_line_said_before(tmp_path, takes):
    files = Files(tmp_path / "Sam_Rivers_Mechanical_Engineering - 12:22.pdf", takes)
    assert attach(files) is True
    assert files.chosen == files.path.name and not files.window


def test_a_path_that_is_not_ours_is_never_opened(tmp_path):
    """The typing does not arrive: the window is closed, and nobody else's file is sent."""
    files = Files(tmp_path / "Sam_Rivers_Mechanical_Engineering - 12:22.pdf", 0)
    assert attach(files) is False
    assert files.chosen is None and "press return" not in files.did and not files.window and files.line is None


def test_an_application_is_no_change_to_the_last_answer():
    s = SimpleNamespace(cfg=SimpleNamespace(data_dir=""), memory=[], form_said={}, form_left=None, apply_left=None, form_open={}, form_needs=[], clock=SimpleNamespace(now=lambda: 0.0))
    b = SimpleNamespace(cfg=SimpleNamespace(max_seconds=60, max_turns=5, guide=False, dry_run=False), provider=SimpleNamespace(brief=True), revising=True, form_asks=[], hints=[])
    assert Session.check_form(s, b, SAID, {}) is True
    assert b.apply_on and b.revising is False
