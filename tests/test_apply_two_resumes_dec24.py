"""24 December, a real Workday form: Simplify's resume stayed beside the user's own, because the bin that takes it away stands
18 pixels under its name. And three smaller things from the same runs. The people and the files here are made up."""

import asyncio
from types import SimpleNamespace

import pytest

from test_apply_dec24 import script
from test_sheet_dec22 import H, W, control, text

from qwenfall import details
from qwenfall.brain import apply
from qwenfall.brain.apply import agrees, pick
from qwenfall.brain.forms import Field

OLD, MINE = "Sam_Rivers_resume.pdf", "Sam_Rivers_Engineering.pdf"


def row(name, y, named=True):
    """A file as Workday shows it: its name, its size, and a bin in the middle of both and of the line under them."""
    return [text(name, 398, y, 180, 13), text("81.2 KB", 398, y + 20, 50, 13)], control("AXButton", f"Delete {name}" if named else "Delete", 885, y + 7, 34, 35)


def upload(names, named=True, y=300):
    texts, bins = [text("Resume/CV", 380, 200, 80, 20)], []
    for i, name in enumerate(names):
        t, b = row(name, y + 92 * i, named)
        texts, bins = texts + t, [*bins, b]
    return [*texts, *bins, control("AXButton", "Select files", 600, y + 92 * len(names) + 40, 90, 20)]


def page_of(items):
    return apply.Page(SimpleNamespace(width=W, height=H), items, [], apply.Panel(), "https://example.com/apply")


def run(names, tmp_path, named=True, stuck=False):
    """What the resume step presses, until it has nothing more to do."""
    mine, app = tmp_path / MINE, script()
    mine.write_bytes(b"%PDF")
    app.left.resume, app.at_end, app.left.simplify = str(mine), True, False  # nobody else is at work here
    here, pressed = list(names), []

    def page():
        return page_of(upload(here, named))

    async def click(el, name="", *_more):
        pressed.append((el.get("label") or name, el["y"]))
        if not stuck:
            here.pop(round((el["y"] - 307) / 92))

    async def until(good, *_):
        now = page()
        return good(now), now

    async def attach(_put, path):
        pressed.append("attach")
        here.append(path.name)
        return True

    async def top():
        pass

    app.click, app.until, app.attach, app.top = click, until, attach, top
    for _ in range(9):
        if not asyncio.run(app.file(page())):
            break
        app.seen.discard("resume")
    return here, pressed, app


@pytest.mark.parametrize("named", [True, False])
def test_the_old_resume_goes_and_theirs_is_put_there(tmp_path, named):
    here, pressed, app = run([OLD], tmp_path, named)
    assert here == [MINE] and len(pressed) == 2 and pressed[-1] == "attach" and app.open == {}


@pytest.mark.parametrize("named", [True, False])
@pytest.mark.parametrize("names", [[OLD, MINE], [MINE, OLD]])
def test_with_both_there_only_the_old_one_goes(tmp_path, names, named):
    here, pressed, app = run(names, tmp_path, named)
    assert here == [MINE] and len(pressed) == 1 and app.open == {}


def test_a_transcript_beside_theirs_stays(tmp_path):
    names = ["Sam_Rivers_transcript.pdf", MINE]
    here, pressed, _ = run(names, tmp_path)
    assert here == names and pressed == []


def test_an_old_one_that_cannot_be_taken_away_is_told_and_no_third_is_added(tmp_path):
    here, pressed, app = run([OLD, MINE], tmp_path, stuck=True)
    assert here == [OLD, MINE] and "attach" not in pressed and len(pressed) <= 3
    assert OLD in app.open["Resume"][0] and "still there" in app.open["Resume"][0]


def test_the_bin_of_another_file_is_never_taken():
    texts, theirs = row(MINE, 392)
    old = text(OLD, 398, 300, 180, 13)
    assert apply.takes_away(old, [old, texts[0]], [theirs]) is None


@pytest.mark.parametrize("tall", [14, 31])
def test_a_list_learns_how_far_the_wheel_moves_it(tall):
    """The lines of a real Workday list are 14 pixels tall, and were left out of the measure: 14 turns to reach New Jersey."""
    app = script()
    app.worth, app.wheeled = 1.0, 200
    before = [text(f"State {i}", 200, 400 + 40 * i, 90, tall) for i in range(8)]
    app.turned_by(before, [{**el, "y": el["y"] - 100} for el in before])
    assert app.worth == pytest.approx(0.5)


def test_what_no_page_waits_for_is_not_asked():
    app, asked = script(), []

    async def walk():
        app.open = {"Phone Extension": ("", [], False)}

    app.walk, app.ask, app.b.form_skips = walk, asked.append, False
    page = page_of([text("Errors Found", 200, 200, 90, 14)])
    with pytest.raises(apply.Ended, match="does not go on"):
        asyncio.run(app.refused(page, "Errors Found"))
    assert asked == []
    named = page_of([text("The field Phone Extension is required and must have a value.", 200, 200, 400, 14)])
    app.refusals = 0
    asyncio.run(app.refused(named, "The field Phone Extension is required and must have a value."))
    assert [list(a) for a in asked] == [["Phone Extension"]]


def test_the_country_code_of_the_us_is_plus_one_and_no_extension():
    """The user: "phone extension is +1, I'm from the US". That is the country code, a list of its own beside the number."""
    app = script()
    app.known = details.read("Phone: (555) 010-7788\nPhone country: United States of America\n")
    code = Field("Country Phone Code", "popup", control("AXButton", "Country Phone Code", 100, 300, 300, 30), "", options=[])
    extension = Field("Phone Extension", "text", control("AXTextField", "Phone Extension", 100, 400, 300, 30), "", options=[])
    ways = app.ways(code)
    assert pick(code, ways, ["Afghanistan (+93)", "Canada (+1)", "United States of America (+1)"]) == 2
    code.value = "United States of America (+1)"
    assert agrees(code, ways)
    code.value = "Canada (+1)"
    assert not agrees(code, ways)
    assert not app.ways(extension)
