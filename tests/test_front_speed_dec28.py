"""Less waiting before the first action: no model call to say that "this page" is no follow-up, and the planner's model
loaded before a request wants it. No model and no network."""

import asyncio
from types import SimpleNamespace

import pytest

from tantis.brain import answers
from tantis.config import Config
from tantis.providers import openai_compatible as compatible
from tantis.server import session as session_module


@pytest.mark.parametrize("text", ["summarize this page", "who made this video", "what is on my screen", "explain this website to me in simple words"])
def test_what_is_on_the_screen_is_no_follow_up(text):
    assert not answers.may_follow_up(text)


@pytest.mark.parametrize(
    "text",
    ["and on this page?", "what about this video", "put it on this page", "is it cheaper on this site", "open that video", "find one on this page too", "and tomorrow?"],
)
def test_what_may_point_back_is_still_asked(text):
    assert answers.may_follow_up(text)


def loads(monkeypatch, spec, **cfg):
    sent = []

    async def post(url, *, headers, payload, base_url="", timeout=None):
        sent.append((url, payload))
        return {}

    monkeypatch.setattr(compatible, "post_json", post)
    did = asyncio.run(compatible.load(Config(**cfg), spec))
    assert did == bool(sent)
    return sent


def test_the_model_is_loaded_and_asked_nothing(monkeypatch):
    assert loads(monkeypatch, "ollama:qwen3.5:4b") == [
        ("http://localhost:11434/api/generate", {"model": "qwen3.5:4b", "stream": False})
    ]


@pytest.mark.parametrize("spec", ["fake:demo", "openrouter:google/gemini", "chatgpt", "ollama"])
def test_only_a_model_of_ollama_on_this_mac_is_loaded(monkeypatch, spec):
    assert loads(monkeypatch, spec) == []


def test_one_on_another_computer_is_left_alone(monkeypatch):
    monkeypatch.setenv("TANTIS_OLLAMA_BASE_URL", "http://192.0.2.1:11434/v1")
    assert loads(monkeypatch, "ollama:qwen3.5:4b") == []


def test_no_ollama_is_no_error(monkeypatch):
    async def post(*a, **k):
        raise compatible.ProviderError("HTTP 404")

    monkeypatch.setattr(compatible, "post_json", post)
    assert not asyncio.run(compatible.load(Config(), "ollama:qwen3.5:4b"))


@pytest.mark.parametrize("text, revised", [("now summarize this page", False), ("and make it shorter", True), ("you forgot the price", True)])
def test_a_request_about_the_page_does_not_revise_the_last_answer(monkeypatch, text, revised):
    """28 December: the small model said "followup" of "summarize this page" after "why is the sky blue" (1 of 36 such pairs)."""

    async def follows(*a):
        return True

    monkeypatch.setattr(session_module, "follows", follows)
    s = session_module.Session(Config())
    s.memory, s.mode = "x", "drive"
    s._history = [(s.clock.now(), "drive", "why is the sky blue", "Sunlight is scattered.", True)]
    s.last_answer = (s.clock.now(), "drive", "why is the sky blue", "Sunlight is scattered.")
    b = SimpleNamespace(provider=None, cfg=SimpleNamespace(draw=True), hints=[], private_hints=[], revising=False)
    asyncio.run(s.check_follow_up(b, text))
    assert b.revising is revised
