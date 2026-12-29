"""Drive leaves the user mouse and keyboard while it looks, thinks and opens
apps. "Enter Autopilot" goes out once per task, before the first line that
uses the mouse, or the keys as part of several steps."""

import asyncio
import json

import pytest

from tantis.commands import Command
from tantis.providers.fake import FakeProvider
from tantis.server.dispatch import hands_on
from test_server import ack, client, send, until


def planner(monkeypatch, *turns):
    class Planner(FakeProvider):
        n = 0

        async def stream(self, *a, **kw):
            Planner.n += 1
            yield turns[min(Planner.n, len(turns)) - 1]

    monkeypatch.setattr("tantis.server.session.get_provider", lambda *_: Planner())
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")  # a task's start checks that one is set


def drive(**kw):
    return client("drive", drive_consent=True, capabilities=["autopilot"], **kw)


async def events(ws, answer=True, front=None):
    """Acknowledges every line and answers every question; the lines, the
    questions and the errors until the task ends."""
    lines, asked, errors = [], [], []
    async with asyncio.timeout(8):
        while True:
            e = json.loads(await ws.recv())
            kind, data = e["type"], e["data"]
            if kind == "computer.commands":
                for c in data["cmds"]:
                    lines.append(c["line"])
                    await ack(ws, c)
            elif kind == "confirm.request":
                asked.append(data)
                lines.append("?")
                if front:  # the user goes to another app during the countdown
                    await send(ws, "client.state", drive_consent=True, frontmost_app=front)
                await send(ws, "confirm.reply", confirm_id=data["confirm_id"], approved=answer)
            elif kind == "error":
                errors.append(data)
            elif kind == "computer.label.updated" and data["label"] == "Listening":
                return lines, asked, errors


def run(answer=True, text="do the thing", again=None, **kw):
    async def go():
        async with drive(**kw) as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            await send(ws, "input.text.append", text=text)
            out = await events(ws, answer)
            if again:
                await send(ws, "input.text.append", text=again)
                return out, await events(ws, answer), s
            return (*out, s)

    return asyncio.run(go())


PAGE = 'open "https://example.com"'


def did(lines):
    """The lines without the closing `done`, which the client gets too."""
    return [x for x in lines if not x.startswith("done")]


def test_opening_a_page_does_not_ask(monkeypatch):
    planner(monkeypatch, f'{PAGE}\ndone "ok"\n', 'done "ok"\n')
    lines, asked, _, _ = run()
    assert asked == [] and did(lines) == [PAGE]


def test_only_writing_does_not_ask(monkeypatch):
    """An essay into the field the user is in."""
    planner(monkeypatch, 'type "The first part. "\ntype "The second part."\ndone "ok"\n', 'done "ok"\n')
    lines, asked, _, _ = run()
    assert asked == [] and did(lines) == ['type "The first part. "', 'type "The second part."']


def test_a_message_is_typed_on_autopilot(monkeypatch):
    """19 December: a reply in Messages was typed and sent, no click was
    needed, and nothing said to leave the mouse and keys alone."""
    planner(monkeypatch, f'{PAGE}\ntype "Three places"\npress return\ndone "sent"\n', 'done "sent"\n')
    lines, asked, _, _ = run()
    assert did(lines) == [PAGE, "?", 'type "Three places"', "press return"] and len(asked) == 1


@pytest.mark.parametrize(
    "verb, key, before, asks",
    [
        ("el_press", None, [], True),
        ("el_type", None, [], True),
        ("el_focus", None, [], True),
        ("hold", "mouse", [], True),
        ("hold", "shift", [], False),
        ("press", None, [], False),
        ("press", None, ["type"], True),
        ("type", None, ["type"], False),
        ("type", None, ["press"], True),
        ("type", None, ["type", "open"], True),
        ("open", None, ["type", "press"], False),
        ("quit", None, ["open"], False),
        ("wait", None, ["open"], False),
    ],
)
def test_what_counts_as_hands_on(verb, key, before, asks):
    assert hands_on(Command(verb, {"key": key}, verb), before) is asks


@pytest.mark.parametrize("front, typed", [("Safari", []), ("Notes", ['type "Milk"'])])
def test_keys_do_not_follow_the_user_into_another_app(monkeypatch, front, typed):
    """Notes is in front when the countdown starts. Gone to Safari by its end:
    nothing is typed until the model has looked again."""
    planner(monkeypatch, 'press tab\ntype "Milk"\ndone "ok"\n', 'done "looked again"\n')

    async def go():
        async with drive() as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            await send(ws, "client.state", drive_consent=True, frontmost_app="Notes")
            await send(ws, "input.text.append", text="do the thing")
            return await events(ws, front=front)

    lines, asked, _ = asyncio.run(go())
    assert len(asked) == 1 and did(lines) == ["press tab", "?", *typed]


@pytest.mark.parametrize(
    "line",
    ["click 10 10", "double 10 10", "scroll 10 10 0 100", "drag 1 1 20 20", "move 5 5", 'type "Milk"', "press tab"],
)
def test_the_first_hands_on_line_asks_once(monkeypatch, line):
    planner(monkeypatch, f'press down\n{line}\nclick 60 60\ndone "ok"\n', 'done "ok"\n')
    lines, asked, _, s = run()
    assert len(asked) == 1 and asked[0]["autopilot"] is True and asked[0]["summary"] == "Enter Autopilot"
    at = [lines.index(x) for x in ("press down", "?", line, "click 60 60") if x in lines]
    assert len(at) == 4 and at == sorted(at)
    assert not s.autopilot  # it ended with the task


def test_no_means_nothing_is_clicked_and_no_error_is_shown(monkeypatch):
    planner(monkeypatch, 'click 10 10\ntype "Milk"\n')
    lines, asked, errors, _ = run(answer=False)
    assert lines == ["?"] and len(asked) == 1 and errors == []


def test_every_request_asks_again(monkeypatch):
    planner(monkeypatch, 'click 10 10\ndone "ok"\n')
    first, second, _ = run(again="do it again please")
    assert len(first[1]) == 1 and len(second[1]) == 1


def test_a_spoken_scroll_is_at_the_users_own_pointer(monkeypatch):
    planner(monkeypatch, 'done "ok"\n')
    lines, asked, _, _ = run(text="scroll down")
    assert asked == [] and lines[0].startswith("scroll")


def test_a_client_that_cannot_ask_is_not_asked(monkeypatch):
    planner(monkeypatch, 'click 10 10\ndone "ok"\n')

    async def go():
        async with client("drive", drive_consent=True) as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            await send(ws, "input.text.append", text="do the thing")
            c = (await until(ws, "computer.commands"))["cmds"][0]
            assert c["line"] == "click 10 10"

    asyncio.run(go())


# ------------------------------------------------------ what was done, at the end
def summary(monkeypatch, script, text="turn off Bluetooth", mode="drive"):
    """The summary the app gets with the finished task, or None."""
    planner(monkeypatch, script)

    async def go():
        async with client(mode, drive_consent=True, capabilities=["autopilot"]) as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            await send(ws, "input.text.append", text=text)
            found = []
            async with asyncio.timeout(8):
                while True:
                    e = json.loads(await ws.recv())
                    if e["type"] == "computer.commands":
                        for c in e["data"]["cmds"]:
                            await ack(ws, c)
                    elif e["type"] == "confirm.request":
                        await send(ws, "confirm.reply", confirm_id=e["data"]["confirm_id"], approved=True)
                    elif e["type"] == "task.updated" and e["data"]["state"] == "done":
                        found.append(e["data"].get("summary"))
                    elif e["type"] == "computer.label.updated" and e["data"]["label"] == "Listening":
                        return found

    return next((f for f in asyncio.run(go()) if f), None)


def test_a_task_that_acted_ends_with_its_summary(monkeypatch):
    assert summary(monkeypatch, 'click 10 10\ndone "Bluetooth turned off"\n') == "Bluetooth turned off"
    assert summary(monkeypatch, 'press tab\ntype "Milk"\ndone\n', text="write Milk in this note") == "Done"


def test_questions_instant_commands_and_opening_an_app_have_none(monkeypatch):
    assert summary(monkeypatch, 'answer "Eight."\ndone "answered"\n', text="how many legs does a spider have?") is None
    assert summary(monkeypatch, 'open "Notes"\ndone "Opened Notes"\n', text="get Notes ready for me") is None
    assert summary(monkeypatch, 'click 1 1\ndone "never asked"\n', text="open Safari") is None  # instant


def test_what_was_found_on_an_opened_page_is_said(monkeypatch):
    """20 December: the video was found on the page that was opened, and the app showed nothing."""
    found = "Found it: Last Person Standing Wins $250,000 (1mo ago)"
    script = f'open "https://www.youtube.com/@MrBeast/videos"\ndone "{found}"\n'
    assert summary(monkeypatch, script, text="get the newest upload of that channel ready for me") == found
    for nothing_more in ("Opened Notes.", "Notes is now open", "Done."):
        assert summary(monkeypatch, f'open "Notes"\ndone "{nothing_more}"\n', text="get Notes ready for me") is None


def test_the_summary_starts_with_a_capital(monkeypatch):
    for line, shown in (
        ("summary saved in a new note", "Summary saved in a new note"),
        ("iPhone added to the list", "iPhone added to the list"),
        ("example.com added to the list", "example.com added to the list"),
    ):
        assert summary(monkeypatch, f'click 10 10\ndone "{line}"\n') == shown


def test_a_dry_run_has_none(monkeypatch):
    assert summary(monkeypatch, 'click 10 10\ndone "Bluetooth turned off"\n', mode="dry-run") is None
