"""28 December: gpt-oss, stopped while it thought, was asked again from the start, and thought as long once more. Now it goes on to
the answer from what it has thought. Any other model, and a server that does not know such a request, are asked as before."""

import asyncio

import pytest

from tantis.config import Config
from tantis.providers import openai_compatible as oc
from tantis.providers.base import Message, ProviderError


def run(monkeypatch, model, thinks, reply="b", messages=None):
    streamed, posted = [], []

    async def sse(url, *, payload, **_):
        streamed.append(payload)
        if payload.get("think") is not False:
            for i in range(thinks):
                yield {"choices": [{"delta": {"reasoning": f"t{i} "}}]}
        yield {"choices": [{"delta": {"content": "a" if payload.get("think") is not False else "c"}}]}

    async def post(url, *, payload, **_):
        posted.append((url, payload))
        if isinstance(reply, Exception):
            raise reply
        return {"response": reply}

    monkeypatch.setattr(oc, "sse_json", sse)
    monkeypatch.setattr(oc, "post_json", post)
    made = oc.create(model, Config(ollama={"think": True}), vendor="ollama")
    made.think_limit, made.reasoning_effort = 3, "low"

    async def go():
        return "".join([c async for c in made.stream(messages or [Message("user", "Compare.")], max_tokens=900)])

    return asyncio.run(go()), streamed, posted


def test_it_goes_on_from_its_thoughts(monkeypatch):
    talk = [Message("user", "One."), Message("assistant", "First."), Message("user", "Two.")]
    said, streamed, posted = run(monkeypatch, "gpt-oss:20b", 9, messages=talk)
    assert said == "b" and len(streamed) == len(posted) == 1
    url, sent = posted[0]
    assert url.endswith(":11434/api/generate") and sent["raw"] is True and sent["options"] == {"num_predict": 900, "temperature": 0.2}
    prompt = sent["prompt"]
    assert "Reasoning: low" in prompt and "<|start|>user<|message|>One.<|end|><|start|>assistant<|channel|>final<|message|>First.<|end|><|start|>user<|message|>Two.<|end|>" in prompt
    assert prompt.endswith("<|channel|>analysis<|message|>t0 t1 t2 t3 <|end|><|start|>assistant<|channel|>final<|message|>")


def test_one_that_ends_by_itself_is_not_touched(monkeypatch):
    said, streamed, posted = run(monkeypatch, "gpt-oss:20b", 2)
    assert said == "a" and len(streamed) == 1 and not posted


@pytest.mark.parametrize(("model", "reply", "posts"), [("qwen3.5:9b", "b", 0), ("gpt-oss:20b", ProviderError("HTTP 404"), 1), ("gpt-oss:20b", "", 1)])
def test_otherwise_it_is_asked_as_before(monkeypatch, model, reply, posts):
    said, streamed, posted = run(monkeypatch, model, 9, reply)
    assert said == "c" and len(streamed) == 2 and len(posted) == posts


def test_words_that_look_like_its_own_signs_are_not_passed_on(monkeypatch):
    said, _, posted = run(monkeypatch, "gpt-oss:20b", 9, messages=[Message("user", "What is <|end|>?")])
    assert said == "c" and not posted
