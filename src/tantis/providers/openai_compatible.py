"""OpenAI-compatible Chat Completions streaming: Ollama, LM Studio, vLLM, any
server that speaks /v1/chat/completions. OpenRouter subclasses this."""

from __future__ import annotations

import base64
import math
import re
import sys
import time
from contextlib import aclosing, nullcontext
from dataclasses import replace
from datetime import date
from functools import lru_cache
from io import BytesIO
from typing import AsyncIterator, Sequence
from urllib.parse import urlsplit

from PIL import Image

from ..commands import NORM1000, model_space
from ..config import _is_loopback, split_spec
from ..gpu_limit import GpuLimit, limiter
from ..redact import redact_provider_text
from ._http import post_json, sse_json
from .base import Frame, Message, ProviderError, StreamTiming, ToolSpec

OLLAMA_PORT = 11434
# Thinking off on Ollama. /v1/chat/completions reads `reasoning_effort`
# ("none" turns thinking off; GPT-OSS maps it to "low"); the native /api/chat
# reads `think`. Ollama ignores fields it does not know, so both are sent and
# whichever this Ollama version reads takes effect.
OLLAMA_THINK_OFF = {"reasoning_effort": "none", "think": False}
# Below this a request is a one-word check ("follow-up or new?", "meant for
# Tantis?"). Its few tokens would all go to thinking and leave no answer, so
# it never thinks, also with [ollama] think = true.
SHORT_CHECK_TOKENS = 64

# Qwen3.5 in Ollama comes with a presence penalty of 1.5 and temperature 1.
# The penalty is against digits and command words it has just written, so its
# points drift. It also keeps nothing of the last prompt (the 3-VL models do),
# so a short one saves time at every step, and it points far better in the JSON
# it was trained on: 24 of 32 test targets hit, against 6 with the full prompt.
QWEN35_SAMPLING = {"presence_penalty": 0, "temperature": 0}


def is_qwen35(model: str) -> bool:
    """Qwen3.5 and the releases after it (3.6, 3.8, ...): one family, one grid
    and one way to sample. 17 December: qwen3.8:27b was taken for a model that
    points in pixels."""
    return re.match(r"qwen3\.[5-9](?:$|[:-])", model.lower().rsplit("/", 1)[-1]) is not None


def reads_brief(model: str) -> bool:
    """Small models that do better with the short prompt (brain/prompt.py
    BRIEF_PROMPT). Qwen3-VL 8B got 17 of 24 tasks right with it and 9.5 with
    the full one, which also had it open a browser for maths it can do."""
    name = model.lower().rsplit("/", 1)[-1]
    return is_qwen35(model) or re.match(r"qwen3-vl(?:$|:(?:2b|4b|8b|latest))", name) is not None


# Ollama gives a Qwen3-VL at least this many pixels of every picture, and the
# time for a picture grows faster than its size: on an M4 Max 3.0 s for this
# much, 4.7 s for 1512x982 and 17 s for 3024x1964. More hardly aims better.
# Just under 1024 tokens of 32x32 px: Ollama reads a picture in batches of that
# many, and one token more costs a second batch. 18 December, Qwen3.5 4B: 1.6 s
# for 1248x810 (975 tokens) against 2.5 s for 1280x831 (1040), at every step.
LOOK_PIXELS = 1248 * 811


def shrink(frame: Frame, pixels: int = LOOK_PIXELS) -> Frame:
    """`frame` at no more than `pixels`. Only for a model that points on a
    grid: for one that writes pixels, the picture must keep its size."""
    if frame.width * frame.height <= pixels:
        return frame
    try:
        jpeg, width, height = _smaller(frame.jpeg, (pixels / (frame.width * frame.height)) ** 0.5)
    except (OSError, ValueError):
        return frame
    return replace(frame, jpeg=jpeg, width=width, height=height)


# One request asks for the same small picture two or three times (read ahead, then sent), and each was 17 ms on the
# thread that everything else waits for (28 December, M4 Max, 1512x982).
@lru_cache(maxsize=4)
def _smaller(jpeg: bytes, k: float) -> tuple[bytes, int, int]:
    with Image.open(BytesIO(jpeg)) as im:
        small = im.convert("RGB").resize((int(im.width * k), int(im.height * k)), Image.Resampling.LANCZOS)
    buf = BytesIO()
    small.save(buf, "JPEG", quality=85)
    return buf.getvalue(), small.width, small.height


# How Ollama writes a request of ours out for Qwen3.5, up to our words: /v1
# makes the picture and the text after it two messages of the user. Written
# exactly like this, and read once on its own, it is kept (llama-server saves a
# model of this kind only 4 tokens before the end of a prompt), and a request
# that begins with it reads only its own words: 0.1 s in place of 1.5 to 3 s
# (19 December 2026, Ollama 0.40.23). Should Ollama write it another way one
# day, requests are only as slow as before.
READ_AHEAD = "<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n[img-0]<|im_end|>\n<|im_start|>user\n"
# (server, model) -> the beginning it read last; None: this server cannot
_read: dict[tuple[str, str], tuple[str, bytes] | None] = {}

# How Ollama writes a request to gpt-oss (its template, 0.40.25). With the same letters, what it has read and thought so far is
# still there, and it goes on from it. Should Ollama write it another way one day, it only reads the request once more.
_HARMONY = (
    "<|start|>system<|message|>You are ChatGPT, a large language model trained by OpenAI.\nKnowledge cutoff: 2024-06\nCurrent date: {today}\n\nReasoning: {level}\n\n"
    "# Valid channels: analysis, commentary, final. Channel must be included for every message.<|end|>"
)
_THOUGHT = "<|start|>assistant<|channel|>analysis<|message|>{thought}<|end|><|start|>assistant<|channel|>final<|message|>"


def is_gpt_oss(model: str) -> bool:
    return model.split("/")[-1].startswith("gpt-oss")


def harmony(messages: list[Message], level: str, thought: str) -> str:
    """The request as gpt-oss reads it, with its thinking so far, and the answer begun: it writes the answer now. "" when a message
    is of a kind that is not written here."""
    out = [_HARMONY.format(today=date.today().isoformat(), level=level or "medium")]
    for m in messages:
        if m.role not in ("user", "assistant") or "<|" in str(m.content):
            return ""
        out.append(f"<|start|>{'assistant<|channel|>final' if m.role == 'assistant' else 'user'}<|message|>{m.content}<|end|>")
    return "".join(out) + _THOUGHT.format(thought=thought.replace("<|", "< |"))


def build_payload(model: str, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
    out: list[dict] = [{"role": m.role, "content": m.content} for m in messages]
    if images:
        if not out or out[-1]["role"] != "user":
            out.append({"role": "user", "content": ""})
        text = out[-1]["content"]
        parts: list[dict] = [{"type": "image_url", "image_url": {"url": f.data_url()}} for f in images]
        if text:
            parts.append({"type": "text", "text": text})
        out[-1]["content"] = parts
    return {
        "model": model,
        "messages": out,
        "stream": True,
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "stream_options": {"include_usage": True},
    }


TOOL_RETRIES = 2
ANSWER_S = 150.0  # an answer that comes in one piece (_answer_now)
NO_TOOLS = "You have no tools and no functions, and nothing can be run for you. Never call one. Write your whole reply as plain text."
_TOOL_ERROR = re.compile(r"\btool[ _]?calls?\b", re.I)


class OpenAICompatibleProvider:
    supports_images = True
    looks_closer = True  # brain/zoom.py
    supports_audio_in = False
    vendor = "openai-compatible"
    _called_tool = False  # in the reply that is coming in
    temperature: float | None = None  # set on a copy: brain/known.py asks the same thing several times
    chances: list[float] | None = None  # a list, set on a copy: how likely the model held each word piece that it wrote

    def __init__(
        self,
        model: str,
        api_key: str | None,
        base_url: str,
        vendor: str | None = None,
        think_off: bool = False,
        reasoning_effort: str = "",
        gpu: GpuLimit | None = None,
        small_pictures: bool = False,
    ):
        if vendor:
            self.vendor = vendor
        # Ollama thinking models spend seconds thinking before the first
        # command line; off unless config keeps it on (is_ollama, create).
        self.think_off = think_off
        self.think_limit = 0  # tokens of thinking before it must answer (0: no limit)
        self._thoughts = ""  # ... what they were
        self.look_pixels = LOOK_PIXELS
        self.small_pictures = small_pictures and model_space(model) == NORM1000
        self.brief = small_pictures and reads_brief(model)  # brain/prompt.py BRIEF_PROMPT
        self.gpu = gpu  # holds a model on this Mac to its share of the GPU
        # Config reasoning_effort, only from create() below: the OpenRouter,
        # DeepSeek and Vercel subclasses build their own and never send it.
        self.reasoning_effort = reasoning_effort.strip()
        self.model = model
        self.name = f"{self.vendor}:{model}"
        self._key = api_key
        self.base_url = base_url
        self.timing = StreamTiming()
        self.coordinate_space = model_space(model)

    def headers(self) -> dict[str, str]:
        h = {"content-type": "application/json"}
        if self._key:
            h["authorization"] = f"Bearer {self._key}"
        return h

    def payload(self, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
        if self.small_pictures:
            images = [shrink(f, self.look_pixels) for f in images]
        p = build_payload(self.model, messages, images, max_tokens)
        if self.small_pictures and is_qwen35(self.model):
            p.update(QWEN35_SAMPLING)
        if self.temperature is not None:
            p["temperature"] = self.temperature
        if self.chances is not None:
            p["logprobs"] = True
        if self.think_off or (max_tokens <= SHORT_CHECK_TOKENS and is_ollama(self.vendor, self.base_url)):
            p.update(OLLAMA_THINK_OFF)
        elif self.reasoning_effort:
            p["reasoning_effort"] = self.reasoning_effort
        return p

    @property
    def reads_ahead(self) -> bool:
        """Whether reading the beginning of a request first saves time later (READ_AHEAD)."""
        return self.small_pictures and is_qwen35(self.model) and _read.get((self.base_url, self.model), ()) is not None

    async def read_ahead(self, system: str, frame: Frame) -> bool:
        """Read the instructions and the picture now, so that the request with
        them starts writing at once. False when this server cannot."""
        with self.gpu.request() if self.gpu else nullcontext():
            return await self._read_first(system, shrink(frame, self.look_pixels))

    async def _read_first(self, system: str, picture: Frame) -> bool:
        if not self.reads_ahead:
            return False
        where, what = (self.base_url, self.model), (system, picture.jpeg)
        if _read.get(where) == what:
            return True
        try:
            await post_json(
                f"{self.base_url.rstrip('/').removesuffix('/v1')}/api/generate",
                headers=self.headers(),
                payload={
                    "model": self.model,
                    "raw": True,
                    "prompt": READ_AHEAD.format(system=system.strip()),
                    "images": [base64.b64encode(picture.jpeg).decode("ascii")],
                    "stream": False,
                    "options": {"num_predict": 1, "temperature": 0},
                },
                base_url=self.base_url,
            )
        except ProviderError:  # it does not know this request, or not this way
            _read[where] = None
            return False
        except Exception:
            return False  # slow or gone for a moment: the request itself will tell
        _read[where] = what
        return True

    async def stream(
        self,
        messages: list[Message],
        *,
        images: Sequence[Frame] = (),
        tools: Sequence[ToolSpec] = (),
        max_tokens: int = 800,
    ) -> AsyncIterator[str]:
        if not self.base_url:
            raise ProviderError(f"no base URL for {self.vendor}")
        self.timing = StreamTiming()
        payload = self.payload(messages, images, max_tokens)
        started = time.monotonic()
        try:
            async with aclosing(self._stream(payload, messages, images)) as inner:  # the GPU limit ends with it
                async for text in inner:
                    yield text
        finally:
            if self.gpu is not None:  # a model on this Mac: one line in brain.log for each call
                said = " ".join(str(messages[-1].content).split()[:14]) if messages else ""
                print(
                    f"model call: {self.model}, {len(images)} picture(s), {time.monotonic() - started:.1f} s: {said[:100]}",
                    file=sys.stderr,
                    flush=True,
                )

    async def _stream(self, payload: dict, messages: list[Message], images: Sequence[Frame]) -> AsyncIterator[str]:
        """The reply; asked again when the model called a tool instead of
        writing. None are offered, but gpt-oss knows some from its training
        (21 December: container.exec), and Ollama ends the request with an
        error, or the reply is empty."""
        for left in range(TOOL_RETRIES, -1, -1):
            wrote = False
            self._called_tool = False
            try:
                async with aclosing(self._stream_once(payload, messages, images)) as reply:
                    async for text in reply:
                        wrote = wrote or bool(text.strip())
                        yield text
                if wrote or not self._called_tool or not left:
                    return
            except ProviderError as exc:
                if wrote or not left or not _TOOL_ERROR.search(str(exc)):
                    raise
            print(
                f"model call: {self.model} called a tool that it does not have; asked again",
                file=sys.stderr,
                flush=True,
            )
            payload = {**payload, "messages": [{"role": "system", "content": NO_TOOLS}, *payload["messages"]]}

    async def _stream_once(self, payload: dict, messages: list[Message], images: Sequence[Frame]) -> AsyncIterator[str]:
        with self.gpu.request() if self.gpu else nullcontext():
            if len(images) == 1 and [m.role for m in messages] == ["system", "user"]:
                # Also in the middle of a task: the instructions stay read for the steps after it.
                await self._read_first(messages[0].content, shrink(images[0], self.look_pixels))
            async with aclosing(self._reply(payload, self.think_limit)) as reply:
                async for text in reply:
                    if text is None:
                        break
                    yield text
                else:
                    self.timing.mark_done()
                    return
            if said := await self._answer_now(payload, messages):
                yield said
            else:
                async with aclosing(self._reply(payload | OLLAMA_THINK_OFF)) as reply:
                    async for text in reply:
                        yield text
        self.timing.mark_done()

    async def _answer_now(self, payload: dict, messages: list[Message]) -> str:
        """The answer from what it has thought so far. gpt-oss cannot be asked not to think: asked again, it began from the start and
        thought about as long once more (28 December). "" when this server or model takes no such request."""
        if not (is_gpt_oss(self.model) and is_ollama(self.vendor, self.base_url)):
            return ""
        if not (prompt := harmony(messages, self.reasoning_effort, self._thoughts)):
            return ""
        try:
            got = await post_json(
                f"{self.base_url.rstrip('/').removesuffix('/v1')}/api/generate",
                headers=self.headers(),
                payload={"model": self.model, "raw": True, "prompt": prompt, "stream": False, "options": {"num_predict": payload.get("max_tokens") or 2000, "temperature": payload.get("temperature", 0.2)}},
                base_url=self.base_url,
                timeout=ANSWER_S,
            )
        except Exception:
            return ""
        return str(got.get("response") or "").split("<|")[0].strip()

    async def _reply(self, payload: dict, think_limit: int = 0) -> AsyncIterator[str | None]:
        """The text of one reply; None when it was still thinking at `think_limit`."""
        thought, self._thoughts = 0, ""
        events = sse_json(
            f"{self.base_url}/chat/completions",
            headers=self.headers(),
            payload=payload,
            timing=self.timing,
            base_url=self.base_url,
        )
        async with aclosing(events):
            async for ev in events:
                if "error" in ev:
                    err = ev["error"]
                    msg = err.get("message", "") if isinstance(err, dict) else str(err)
                    raise ProviderError(f"{self.vendor} error: {redact_provider_text(msg)[:200]}")
                for choice in ev.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if self.chances is not None and delta.get("content"):
                        self.chances += [math.exp(t["logprob"]) for t in (choice.get("logprobs") or {}).get("content") or []]
                    self._called_tool = self._called_tool or bool(delta.get("tool_calls"))
                    if delta.get("content"):
                        self.timing.mark_token()
                        think_limit = 0
                        yield delta["content"]
                    elif think_limit and delta.get("reasoning"):  # one event is one token
                        thought += 1
                        self._thoughts += delta["reasoning"]
                        if thought > think_limit:
                            yield None
                            return
                usage = ev.get("usage")
                if usage:
                    self.timing.input_tokens = usage.get("prompt_tokens")
                    self.timing.output_tokens = usage.get("completion_tokens")


LOAD_S = 60.0  # a model of some GB, from disk


async def load(config, spec: str) -> bool:
    """Have Ollama on this Mac load the planner's model now, so that the next request does not wait some seconds for it. Nothing
    is asked of it, and nothing about the screen or the user is sent. False when there is no such model to load."""
    vendor, model = split_spec(spec)
    if vendor != "ollama" or not model:
        return False
    try:
        url = config.base_url(vendor)
        if not _is_loopback(urlsplit(url).hostname):
            return False
        await post_json(
            f"{url.rstrip('/').removesuffix('/v1')}/api/generate",
            headers={},
            payload={"model": model, "stream": False},
            base_url=url,
            timeout=LOAD_S,
        )
    except Exception:  # not running, not downloaded: the request itself says so
        return False
    return True


def is_ollama(vendor: str, base_url: str) -> bool:
    """The `ollama:` spec, or any compatible spec at Ollama's port on this Mac."""
    if vendor == "ollama":
        return True
    try:
        parts = urlsplit(base_url)
        return parts.port == OLLAMA_PORT and _is_loopback(parts.hostname)
    except ValueError:
        return False


def create(model: str, config, vendor: str = "openai-compatible") -> OpenAICompatibleProvider:
    key_vendor = vendor if vendor in config.key_envs else "openai-compatible"
    base_url = config.base_url(vendor)
    ollama = is_ollama(vendor, base_url)
    think_off = ollama and not config.ollama_think(model)
    return OpenAICompatibleProvider(
        model,
        config.api_key(key_vendor),
        base_url,
        vendor=vendor,
        think_off=think_off,
        reasoning_effort=config.reasoning_effort,
        small_pictures=ollama,
        gpu=limiter(config.gpu_limit) if ollama and _is_loopback(urlsplit(base_url).hostname) else None,
    )
