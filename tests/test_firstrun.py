"""First-run helpers: doctor fixes in plain words, serve fallbacks, the demo."""

import asyncio
import json
from contextlib import asynccontextmanager
from io import BytesIO

from PIL import Image

import pytest

from ws_test_server import socket_dir, ws_connection

from tantis.cli import (
    build_parser,
    doctor_fixes,
    exit_with_app,
    main,
)
from tantis.commands import Command, parse_all, parse_line
from tantis.config import Config
from tantis.providers import get_provider
from tantis.providers.fake import DEMO_SCRIPT
from tantis.server import Hub
from tantis.server.dispatch import DryRunOnly, WireSink
from tantis.server.session import HEADER, Session

ALL_OK = [
    ("Screen Recording", "ok", ""),
    ("Input Monitoring", "ok", ""),
    ("Post events", "ok", ""),
    ("Accessibility", "ok", ""),
    ("Microphone", "ok", ""),
]


def test_the_defaults_stay_on_this_mac():
    assert Config().provider == "ollama:qwen3.5:4b" and Config().decider == "local"
    assert doctor_fixes(ALL_OK, {"ollama"}, Config()) == []


def test_doctor_explains_missing_permissions_and_the_missing_model():
    perms = [("Screen Recording", "MISSING", ""), ("Accessibility", "ok", ""), ("Microphone", "DENIED", "")]
    fixes = doctor_fixes(perms, set(), Config(), host_app="Terminal")
    text = "\n".join(fixes)
    assert len(fixes) == 3
    assert "Screen Recording is off" in text and "turn on Terminal" in text
    assert "Privacy_ScreenCapture" in text
    assert "Microphone is blocked for Terminal" in text
    assert "The configured model ollama:qwen3.5:4b" in text and "ollama serve" in text
    assert not any("MISSING" in f for f in fixes)


def test_brain_exits_when_the_app_closes_its_stdin(monkeypatch):
    import os
    import signal
    import threading

    fired = threading.Event()
    monkeypatch.setattr(os, "kill", lambda pid, sig: fired.set() if sig == signal.SIGTERM else None)
    r, w = os.pipe()
    exit_with_app(os.fdopen(r, "rb"))
    assert not fired.wait(0.2)  # the app is still there
    os.close(w)  # the app went away
    assert fired.wait(2)


def test_serve_parser_accepts_provider_flags():
    args = build_parser().parse_args(["serve", "--port", "9999", "--provider", "fake:demo", "--decider", "local"])
    assert args.port == 9999 and args.provider == "fake:demo"


def test_serve_treats_off_and_none_pointer_as_disabled(monkeypatch, capsys):
    async def fake_serve(*args, **kwargs):
        return None

    monkeypatch.setattr("tantis.server.serve", fake_serve)
    for value in ("off", "none"):
        args = build_parser().parse_args(["serve", "--provider", "fake:demo", "--decider", "local", "--pointer", value])
        assert args.func(args) in (None, 0)
    captured = capsys.readouterr()
    assert "unknown pointer" not in captured.err and captured.out.count("brain listening on") == 2


def test_demo_script_is_valid_and_harmless():
    parsed = parse_all(DEMO_SCRIPT, width=1280, height=800)
    assert all(isinstance(p, Command) for p in parsed), parsed
    assert [p.verb for p in parsed] == ["say", "move", "click", "type", "done"]
    assert get_provider("fake:demo", Config()).scripts == [DEMO_SCRIPT]


def _frame(seq=1):
    buf = BytesIO()
    Image.new("RGB", (1280, 800), "white").save(buf, "JPEG")
    return HEADER.pack(1, 0.5, seq) + buf.getvalue()


async def _send(ws, kind, **data):
    await ws.send(json.dumps(dict(type=kind, data=data)))


def test_demo_runs_end_to_end_in_dry_run():
    """What the app's "Try a dry run" button does, with no model and no network."""

    async def run():
        hub = Hub(Config(provider="fake:demo", decider="local"))
        with socket_dir() as tmp:
            async with ws_connection(hub.websocket, tmp + "/ws") as ws:
                await _send(ws, "session.create", mode="dry-run", modes=["dry-run"])
                await ws.send(_frame())
                await _send(ws, "input.text.append", text="show me a dry run")
                lines, said = [], []
                async with asyncio.timeout(10):
                    while True:
                        ev = json.loads(await ws.recv())
                        d = ev["data"]
                        if ev["type"] == "computer.commands":
                            for c in d["cmds"]:
                                lines.append(c["line"])
                                await _send(
                                    ws, "computer.command.results", results=[dict(cmd_id=c["cmd_id"], at=1, ok=True)]
                                )
                        elif ev["type"] == "say":
                            said.append(d["text"])
                        elif ev["type"] == "error":
                            raise AssertionError(d)
                        elif ev["type"] == "task.updated" and d["state"] in ("done", "stopped"):
                            assert d["state"] == "done", d
                            break
                return lines, said

    lines, said = asyncio.run(run())
    assert any(line.startswith("click") for line in lines)
    assert any(line.startswith("type") for line in lines)


@asynccontextmanager
async def _session(cfg, mode):
    hub = Hub(cfg)
    with socket_dir() as tmp:
        async with ws_connection(hub.websocket, tmp + "/ws") as ws:
            await _send(ws, "session.create", mode=mode, modes=["dry-run", "background", "drive"], drive_consent=True)
            await ws.send(_frame())
            async with asyncio.timeout(5):
                while not hub.sessions:
                    await asyncio.sleep(0.01)
            yield ws, next(iter(hub.sessions))


@pytest.mark.parametrize("mode", ["background", "drive"])
def test_scripted_model_never_acts_outside_dry_run(mode):
    """Demo picked, Drive allowed: the scripted click and typing must not reach a real app."""

    async def run():
        async with _session(Config(provider="fake:demo", decider="local"), mode) as (ws, s):
            await _send(ws, "input.text.append", text="hi")
            async with asyncio.timeout(5):
                while True:
                    ev = json.loads(await ws.recv())
                    assert ev["type"] != "computer.commands", ev
                    if ev["type"] == "error":
                        assert ev["data"]["code"] == "dry_run_only", ev
                        assert "dry-run only" in ev["data"]["message"]
                        break
            # The MCP/control path and a per-task provider override are refused too.
            with pytest.raises(DryRunOnly):
                await s.call("run_task", text="hi", mode=mode)
            assert s.job is None and s.mode == mode

    asyncio.run(run())


def test_per_task_scripted_provider_refused_outside_dry_run():
    async def run():
        async with _session(Config(provider="ollama:some-model", decider="local"), "background") as (_, s):
            with pytest.raises(DryRunOnly):
                await s.call("run_task", text="hi", provider="fake:demo")
            assert s.job is None

    asyncio.run(run())


def test_scripted_sink_refuses_each_line_outside_dry_run():
    """Defence in depth: even if the mode changed mid-task, scripted lines stay unsent."""
    s = Session(Config())
    s.mode = "background"
    res = asyncio.run(WireSink(s, scripted=True).execute(parse_line("click 640 360"), None))
    assert res.error == "dry_run_only"
    s.tasks.close()


def test_serve_explains_a_busy_port_on_any_platform(monkeypatch, capsys):
    import errno

    import tantis.server as server

    async def busy(*args, **kwargs):
        raise OSError(errno.EADDRINUSE, "address already in use")

    monkeypatch.setattr(server, "serve", busy)
    assert main(["serve", "--port", "8799", "--provider", "fake:demo"]) == 2
    assert "port 8799 is already in use" in capsys.readouterr().err


def test_cli_refuses_live_with_scripted_model(capsys):
    assert main(["run", "--live", "--yes-live", "--provider", "fake:demo", "--text", "hi", "--no-tap"]) == 2
    assert "dry-run only" in capsys.readouterr().out


def test_cli_live_without_a_terminal_aborts_cleanly(monkeypatch, capsys):
    """--live with no terminal for the confirmation aborts instead of raising EOFError."""

    def no_tty(prompt=""):
        raise EOFError

    def fail_run(*args, **kwargs):
        raise AssertionError("_run_async should not be reached without a terminal")

    monkeypatch.setattr("builtins.input", no_tty)
    monkeypatch.setattr("tantis.cli._run_async", fail_run)
    assert main(["run", "--live", "--provider", "ollama:test", "--text", "hi"]) == 2
    assert "no terminal" in capsys.readouterr().out
