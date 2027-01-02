"""Tantis uses models on this computer only (since 0.15).

No company's model can be picked anywhere: not as the planner, the safety
check, the speech model or Live, not by a flag, a variable or a config file,
and not through the address of a "local" server or Ollama's own cloud names.
"""

import asyncio

import pytest

from tantis import cli
from tantis.audio.stt import make_stt
from tantis.config import DEFAULT_BASE_URLS, DEFAULT_KEY_ENVS, LOCAL_VENDORS, Config, ConfigError, _is_loopback, load_config
from tantis.decide import DECIDERS, get_decider
from tantis.providers import VENDORS, get_provider
from tantis.server.session import Session

COMPANIES = (
    "openai", "anthropic", "claude", "gemini", "google", "openrouter", "deepseek", "vercel", "chatgpt", "codex",
    "groq", "openai-realtime", "gemini-live", "gemini-computer-use", "qwen", "dashscope", "jev",
)  # fmt: skip
CLOUD_NAMES = ("ollama:gpt-oss:120b-cloud", "ollama:qwen3-coder:480b-cloud", "ollama:glm-4.6:cloud", "ollama:Kimi-K2:1T-Cloud")


def test_the_registries_name_no_company():
    assert set(VENDORS) == {*LOCAL_VENDORS, "fake"}
    assert not set(COMPANIES) & {*VENDORS, *DECIDERS, *DEFAULT_BASE_URLS, *DEFAULT_KEY_ENVS}


def test_the_defaults_are_models_on_this_computer():
    cfg = Config()
    assert (cfg.provider, cfg.decider, cfg.stt) == ("ollama:qwen3.5:4b", "local", "parakeet:v3")
    for vendor in DEFAULT_BASE_URLS:
        assert cfg.base_url(vendor).startswith(("http://localhost:", "http://127.0.0.1:")), vendor


@pytest.mark.parametrize("vendor", COMPANIES)
def test_a_company_is_refused_everywhere(vendor):
    spec = f"{vendor}:some-model"
    with pytest.raises(ValueError, match="local models only"):
        get_provider(spec, Config())
    with pytest.raises(ValueError):
        get_decider(spec, Config())
    with pytest.raises(ValueError):
        make_stt(spec, Config())


@pytest.mark.parametrize("spec", CLOUD_NAMES)
def test_ollamas_cloud_models_are_refused(spec):
    with pytest.raises(ValueError, match="cloud"):
        get_provider(spec, Config())
    with pytest.raises(ValueError):
        get_decider(f"structured:{spec}", Config()).provider  # noqa: B018  (some build it on first use)


def test_a_name_with_cloud_in_it_is_still_a_local_model():
    assert get_provider("ollama:my-cloud-notes:7b", Config()).model == "my-cloud-notes:7b"


OLD = """
provider = "openrouter:google/gemini-3.1-flash-lite"
decider = "openai:gpt-6-luna"
stt = "openai:gpt-4o-mini-transcribe"
click_model = "gemini:gemini-3.5-flash-lite"
solver = "ollama:gpt-oss:20b,openai:gpt-6"
live_provider = "gemini-live:gemini-4-live"
"""


def test_a_config_from_before_falls_back_and_says_so(tmp_path, capsys):
    path = tmp_path / "config.toml"
    path.write_text(OLD)
    cfg = load_config(path)
    fresh, err = Config(), capsys.readouterr().err
    for name in ("provider", "decider", "stt", "click_model", "solver"):
        assert getattr(cfg, name) == getattr(fresh, name), name
        assert f"warning: {name} " in err, name
    assert "local models only" in err


def test_a_variable_from_before_falls_back_too(monkeypatch, capsys):
    monkeypatch.setenv("TANTIS_PROVIDER", "anthropic:claude-haiku-5-5")
    monkeypatch.setenv("TANTIS_STT", "groq:whisper-large-v3-turbo")
    cfg = load_config(None)
    assert (cfg.provider, cfg.stt) == ("ollama:qwen3.5:4b", "parakeet:v3")
    assert capsys.readouterr().err.count("warning:") == 2


@pytest.mark.parametrize("flag", [("--provider", "openai:gpt-6"), ("--decider", "jev"), ("--stt", "openai:whisper-1"), ("--provider", CLOUD_NAMES[0])])  # fmt: skip
def test_a_flag_that_names_a_company_is_an_error(flag, capsys):
    """Typed just now, so it is not quietly replaced."""
    try:
        code = cli.main(["run", *flag, "--text", "hi"])
    except SystemExit as exc:
        code = exc.code
    assert code not in (0, None)
    assert "local models only" in capsys.readouterr().err + str(code)


@pytest.mark.parametrize("url", ["https://api.openai.com/v1", "http://gpu-box.lan:11434/v1", "http://192.168.1.20:11434/v1", "http://127.example.com/v1", "https://localhost.example.com/v1"])  # fmt: skip
@pytest.mark.parametrize("vendor", LOCAL_VENDORS)
def test_a_local_server_has_a_loopback_address(vendor, url, monkeypatch):
    monkeypatch.setenv(f"TANTIS_{vendor.upper().replace('-', '_')}_BASE_URL", url)
    with pytest.raises(ValueError):
        load_config(None).base_url(vendor)


def test_a_tunnel_from_this_computer_is_allowed(monkeypatch):
    monkeypatch.setenv("TANTIS_OLLAMA_BASE_URL", "http://127.0.0.1:11500/v1")
    assert load_config(None).base_url("ollama") == "http://127.0.0.1:11500/v1"
    assert _is_loopback("127.0.0.1")


def test_a_task_cannot_name_a_company():
    """run_task and MCP pass a provider of their own."""

    async def run():
        s = Session(Config(provider="fake:scripted", decider="fake"))
        try:
            with pytest.raises(ValueError, match="local models only"):
                await s.call("run_task", text="hi", mode="dry-run", provider="openai:gpt-6")
            assert s.job is None
        finally:
            await s.close()

    asyncio.run(run())


def test_settings_that_named_a_company_are_gone():
    for name in ("live_provider", "grounder", "codex_bin", "codex_effort"):
        assert not hasattr(Config(), name), name
    with pytest.raises(ConfigError):
        load_config(None, {"provider": "chatgpt:"})


def test_the_command_line_offers_no_company(capsys):
    with pytest.raises(SystemExit):
        cli.main(["run", "--help"])
    text = capsys.readouterr().out.lower()
    for word in ("openrouter", "anthropic", "gemini", "chatgpt", "deepseek"):
        assert word not in text, word


def test_stop_never_leaves_the_session_busy_when_its_caller_is_cancelled():
    async def run():
        s = Session(Config(provider="fake:scripted", decider="local"))
        s.job = asyncio.create_task(asyncio.Event().wait())
        stopper = asyncio.create_task(s.stop(False))
        await asyncio.sleep(0)
        stopper.cancel()
        await asyncio.gather(stopper, return_exceptions=True)
        assert not s.stopping
        await asyncio.gather(s.job, return_exceptions=True)
        s.idle()
        await s.close()

    asyncio.run(run())


def test_scripted_models_need_dry_run_or_a_declared_target_app():
    s = Session(Config(provider="fake:scripted", decider="local"))
    s.local, s.modes, s.mode = False, {"dry-run", "background", "drive"}, "background"
    assert s.scripted_ok("dry-run") and not s.scripted_ok("background")
    s.target_app = "FixtureApp"
    assert s.scripted_ok("background")
    s.consent = True
    assert not s.scripted_ok("drive")
    s.tasks.close()
