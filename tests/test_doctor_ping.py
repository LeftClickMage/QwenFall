"""Exercise doctor through the real adapter of a local server without sending requests."""

from unittest.mock import AsyncMock

import pytest

from tantis import cli
from tantis.config import Config
from tantis.providers import openai_compatible
from tantis.providers.base import ProviderError


@pytest.fixture
def doctor(monkeypatch, capsys):
    cfg = Config(provider="lmstudio:selected", decider="local")
    monkeypatch.setattr(cli, "_config_from_args", lambda args: cfg)
    monkeypatch.setattr(cli, "_perm_checks", lambda: [])
    up = [("lmstudio", "reachable at http://localhost:1234/v1 (1 models)")]
    monkeypatch.setattr(cli, "_local_servers", AsyncMock(return_value=up))
    monkeypatch.setattr(cli, "_port_open", lambda *args: True)
    for check in ("pointer_check", "voice_check"):
        monkeypatch.setattr(cli, check, lambda cfg: ("ok", None))

    from tantis.capture import displays

    monkeypatch.setattr(displays, "list_displays", lambda: [])
    monkeypatch.setattr(displays, "cursor_position", lambda: (0, 0))

    def run(*args, delta=None, fail=False):
        calls = []

        async def stream(url, *, payload, **kwargs):
            calls.append(payload["model"])
            if fail:
                raise ProviderError("model unavailable")
            yield {"choices": [{"delta": delta if delta is not None else {"content": "ok"}}]}

        monkeypatch.setattr(openai_compatible, "sse_json", stream)
        assert cli.main(["doctor", *args]) == 0
        return calls, capsys.readouterr().out

    return run


def test_ping_uses_the_configured_model(doctor):
    calls, output = doctor("--ping")
    assert calls == ["selected"]
    assert "All good" in output


@pytest.mark.parametrize("delta", [{}, {"content": "  "}, {"reasoning_content": "internal"}])
def test_empty_or_thought_only_reply_is_not_a_success(doctor, delta):
    _, output = doctor("--ping", delta=delta)
    # The adapter may raise its own empty-reply error instead; either way the
    # ping must fail and reach the summary.
    assert "  lmstudio:selected" in output and "FAIL" in output
    assert "To fix" in output and "All good" not in output


def test_explicit_pings_replace_the_configured_one_and_failures_reach_the_summary(doctor):
    calls, output = doctor("--ping", "--ping-spec", "lmstudio:first", "--ping-spec", "vllm:second", fail=True)
    assert calls == ["first", "second"]
    assert "model unavailable" in output
    assert "To fix" in output and "All good" not in output


def test_a_company_is_never_pinged(doctor):
    calls, output = doctor("--ping", "--ping-spec", "openai:gpt-6-luna")
    assert calls == [] and "FAIL" in output and "To fix" in output


def test_plain_doctor_does_not_ping(doctor):
    assert doctor()[0] == []
