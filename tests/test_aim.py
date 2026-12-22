"""A click that names its target goes to the control with that name (brain/aim.py)."""

from __future__ import annotations

import asyncio
import json

import pytest

from qwenfall.brain.aim import aim, aim_by_task
from qwenfall.commands import Command, LineParser, Rejected, parse_line
from qwenfall.types import Frame
from test_autopilot import planner
from test_brain import DISPLAY, make
from test_server import client, send

W, H = 1280, 800


def el(title, x, y, w=60, h=20, role="AXButton", **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


ROWS = [el("Edit", 900, 100 + 30 * i, role="AXLink") for i in range(5)]


# ---------------------------------------------------------------- the line
def test_a_name_is_read_and_left_out_of_the_line_that_is_sent():
    c = parse_line('click 412 88 "Archive"', width=W, height=H)
    assert c.args == {"x": 412, "y": 88, "button": "left", "count": 1, "name": "Archive"}
    assert c.raw == "click 412 88 left" and c.as_written == 'click 412 88 "Archive"'
    assert parse_line('double 5 6 "Report"').raw == "double 5 6"


@pytest.mark.parametrize(
    "line", ['click 10 20 "Open" right', 'click 10 20 right "Open"', 'click(10, 20, "Open", right)']
)
def test_options_work_on_either_side_of_the_name(line):
    c = parse_line(line)
    assert c.args["button"] == "right" and c.args["name"] == "Open" and c.raw == "click 10 20 right"


def test_a_line_without_a_name_is_unchanged():
    c = parse_line("click 10 20")
    assert "name" not in c.args and c.raw == "click 10 20" and c.source is None


def test_a_bad_point_or_option_is_still_refused():
    assert isinstance(parse_line('click 5000 20 "Open"', width=W, height=H), Rejected)
    assert isinstance(parse_line('click 10 20 "Open" sideways'), Rejected)


def test_the_name_survives_the_grid():
    (c,) = LineParser(width=W, height=H, space="norm1000").feed('click 500 500 "Archive"\n')
    assert (c.args["x"], c.args["name"]) == (640, "Archive") and '"' not in c.raw
    assert c.as_written == 'click 500 500 "Archive"'


# ------------------------------------------------------------- the control
def test_a_near_miss_goes_to_the_named_control():
    assert aim("Archive", 130, 70, [el("Archive", 100, 100), el("Delete", 100, 60)], W, H)[:2] == (130, 110)


def test_a_point_on_the_control_stays_where_the_model_put_it():
    assert aim("Archive", 102, 101, [el("Archive", 100, 100)], W, H)[:2] == (102, 101)


def test_of_several_with_one_name_the_nearest_wins():
    assert aim("Edit", 890, 163, ROWS, W, H)[2] is ROWS[2]


def test_a_control_far_away_is_not_what_was_meant():
    assert aim("Archive", 1200, 700, [el("Archive", 100, 100)], W, H) is None
    assert aim("Edit", 700, 160, ROWS, W, H) is None


def test_a_partly_matching_name_never_moves_a_click():
    assert aim("Delete", 130, 70, [el("Delete all", 100, 100)], W, H) is None


def test_kind_words_and_case_do_not_matter():
    assert aim("archive button", 130, 70, [el("Archive", 100, 100)], W, H)


def test_the_control_wins_over_the_text_beside_it():
    text = el(None, 130, 100, role="AXStaticText", value="Auto save")
    box = el("Auto save", 100, 100, 16, 16, role="AXCheckBox")
    assert aim("Auto save", 140, 130, [text, box], W, H)[2] is box


def test_text_alone_is_a_target_but_typed_text_is_not():
    assert aim("a.txt", 130, 130, [el(None, 100, 100, role="AXStaticText", value="a.txt")], W, H)
    assert aim("a.txt", 130, 130, [el(None, 100, 100, role="AXTextField", value="a.txt")], W, H) is None


def test_an_open_menu_is_on_top_and_disabled_controls_are_skipped():
    menu = el("Copy", 100, 200, role="AXMenuItem", layer="menu")
    assert aim("Copy", 130, 130, [el("Copy", 100, 100), menu], W, H)[2] is menu
    assert aim("Copy", 130, 130, [el("Copy", 100, 100, enabled=False)], W, H) is None


def test_odd_names_and_elements_are_ignored():
    assert aim("...", 1, 1, [el("...", 0, 0)], W, H) is None
    assert aim("Copy", 1, 1, [{}, {"title": 4}, el("Copy", "1", 0), "x"], W, H) is None


# ----------------------------------------------------------------- the run
def run(script, controls, task="do it", **kw):
    brain, *_ = make(script, **kw)
    brain.controls, sent, asked = controls, [], []
    execute, assess = brain.executor.execute, brain.gate.assess

    async def record(cmd, frame):
        sent.append(cmd.raw)
        return await execute(cmd, frame)

    async def look(cmd, *a, **k):
        asked.append((cmd.raw, [e.get("title") for e in k.get("targets", ())]))
        return await assess(cmd, *a, **k)

    brain.executor.execute, brain.gate.assess = record, look
    asyncio.run(brain.run(task))
    return sent, asked, brain


def test_the_click_that_is_sent_and_checked_is_the_corrected_one():
    async def controls(frame):
        return [el("Archive", 100, 100)]

    sent, asked, brain = run('click 130 70 "Archive"\ndone "ok"\n', controls)
    assert sent[0] == "click 130 110 left"
    assert ("click 130 110 left", ["Archive"]) in asked
    assert any('click 130 70 "Archive"' in line for line in brain.confirmed)  # the model sees its own line


def test_a_client_that_fails_or_is_slow_leaves_the_click_alone(monkeypatch):
    monkeypatch.setattr("qwenfall.brain.loop.AIM_TIMEOUT_S", 0.02)

    async def fails(frame):
        raise RuntimeError("closed")

    async def slow(frame):
        await asyncio.sleep(5)

    for controls in (fails, slow, None):
        assert run('click 130 70 "Archive"\ndone "ok"\n', controls)[0][0] == "click 130 70 left"


def test_the_same_click_with_another_name_is_the_same_click():
    from qwenfall.brain.loop import same_click

    a, b = parse_line('click 10 20 "Archive"'), parse_line("click 12 20")
    assert isinstance(a, Command) and same_click(a, b)


# --------------------------------------------------- the name from the task
def test_the_row_the_user_named_wins_over_the_next_row():
    rows = [el(None, 100, 100 + 20 * i, 80, 16, role="AXStaticText", value=n) for i, n in enumerate(("a.txt", "b.txt"))]
    assert aim_by_task("open b.txt", 120, 108, rows, W, H)[2] is rows[1]


def test_a_gap_beside_the_named_control_goes_to_it():
    assert aim_by_task("Turn off Bluetooth please", 90, 140, [el("Bluetooth", 100, 100)], W, H)[:2] == (130, 110)


def test_another_control_on_the_way_is_never_taken_over():
    file, save = el("File", 100, 100, role="AXMenuButton"), el("Save", 100, 125)
    assert aim_by_task("save this file away", 110, 110, [file, save], W, H)[2] is file
    other = el("More", 100, 100, role="AXMenuButton")
    assert aim_by_task("save this", 110, 110, [other, save], W, H)[:2] == (110, 110)


def test_the_task_moves_a_click_only_a_short_way():
    assert aim_by_task("archive it", 130, 300, [el("Archive", 100, 100)], W, H) is None


def test_a_word_inside_another_word_or_a_tiny_name_is_not_a_name():
    assert aim_by_task("open settings", 130, 125, [el("Set", 100, 100)], W, H) is None
    assert aim_by_task("is it ok", 130, 125, [el("OK", 100, 100)], W, H) is None


def test_the_words_beside_a_switch_mean_the_switch():
    text = el(None, 100, 100, 80, 16, role="AXStaticText", value="Play sounds")
    switch = el("Play sounds", 600, 98, 30, 20, role="AXCheckBox")
    assert aim_by_task("turn off the noises", 120, 108, [text, switch], W, H) == (615, 108, switch)
    below = el("Play sounds", 600, 198, 30, 20, role="AXCheckBox")
    assert aim_by_task("turn off the noises", 120, 108, [text, below], W, H)[2] is text


def test_the_task_corrects_a_click_in_a_run():
    async def controls(frame):
        return [el("Archive", 100, 100)]

    sent, _, _ = run('click 130 90\ndone "ok"\n', controls, task="archive the message")
    assert sent[0] == "click 130 110 left"


# ------------------------------------------- clicks planned before an app opened
def ran(script, **kw):
    brain, provider, *_ = make(script, **kw)
    sent, execute = [], brain.executor.execute

    async def record(cmd, frame):
        sent.append(cmd.raw)
        return await execute(cmd, frame)

    brain.executor.execute = record
    asyncio.run(brain.run("write a note"))
    return sent, brain


def test_a_click_after_open_in_the_same_reply_never_runs():
    sent, brain = ran('open "Notes"\nwait 1\nclick 636 270\ntype "The sea"\ndone "ok"\n', dry_run=False, max_turns=1)
    assert sent == ['open "Notes"', "wait 1"]
    assert any("before seeing what opened" in f for f in brain.feedback)


def test_keys_and_text_after_open_still_run():
    sent, _ = ran('open "Notes"\npress cmd+n\ntype "The sea"\ndone "ok"\n', dry_run=False, max_turns=1)
    assert sent[:3] == ['open "Notes"', "press cmd+n", 'type "The sea"']


def test_a_click_before_open_runs_and_dry_run_records_every_line():
    assert ran('click 10 10\nopen "Notes"\n', dry_run=False, max_turns=1)[0] == ["click 10 10", 'open "Notes"']
    assert "click 636 270 left" in ran('open "Notes"\nclick 636 270 left\n', dry_run=True, max_turns=1)[0]


# ------------------------------------------------------------- in a session
@pytest.mark.parametrize("size, sent", [([1280, 800], "click 130 110 left"), ([640, 400], "click 130 90")])
def test_a_session_asks_the_client_and_ignores_another_frame_size(monkeypatch, size, sent):
    planner(monkeypatch, 'click 130 90\ndone "ok"\n')

    async def go():
        async with client("drive", drive_consent=True, capabilities=["ax.query"]) as (ws, s):
            s.confirmations, s.cfg.provider, lines = False, "openrouter:test/planner", []
            s.ring.push(Frame(b"\xff\xd8jpeg", 1280, 800, s.clock.now(), display=DISPLAY))
            await send(ws, "input.text.append", text="archive it")
            async with asyncio.timeout(8):
                while not lines:
                    e = json.loads(await ws.recv())
                    if e["type"] == "ax.query":
                        reply = {"query_id": e["data"]["query_id"], "elements": [el("Archive", 100, 100)]}
                        await send(ws, "ax.result", frame=size, windows=[], **reply)
                    elif e["type"] == "computer.commands":
                        lines += [c["line"] for c in e["data"]["cmds"]]
            return lines

    assert asyncio.run(go())[0] == sent


def test_a_click_just_outside_a_field_goes_into_it():
    field = el(None, 440, 320, 360, 30, role="AXTextField")
    assert aim_by_task("sign me up", 544, 314, [field], W, H) == (620, 335, field)
    assert aim_by_task("sign me up", 544, 290, [field], W, H) is None


def test_two_points_on_one_switch_click_it_once():
    async def controls(frame):
        return [el("True Tone", 900, 190, 40, 22, role="AXCheckBox")]

    script = 'click 880 200\nwait 1\nclick 860 200\ndone "ok"\n'
    sent, _, _ = run(script, controls, task="turn on True Tone", dry_run=False, max_turns=1)
    assert sent.count("click 920 201 left") == 1
