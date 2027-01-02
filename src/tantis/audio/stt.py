"""Pluggable speech-to-text, on this computer only. Specs:

  parakeet:v3, canary:180m-flash, whisper:small, whisper:turbo
                          a speech model the brain runs itself (audio/local_speech.py)
  whisper-local[:<model>] a Whisper server on this Mac (whisper.cpp or faster-whisper),
                          loopback only (docs/REFERENCE.md: Voice that stays on your Mac)
  openai-compatible:<model> another transcription server on this Mac; the key is optional
  fake:<text>             returns fixed text (tests)

`stt_language` (config, `--stt-language`) is an ISO 639-1 code such as "es"
sent as the transcription `language`; empty means the model detects it.
"""

from __future__ import annotations

import io
import ipaddress
import re
import time
import wave
from typing import Protocol

import httpx

from ..config import Config, split_spec
from ..providers._http import _safe_error_text, client
from .local_speech import LocalTranscription, is_local

LOCAL_VENDOR = "whisper-local"
LOCAL_RATE = 16000  # what Whisper models take; resampling here keeps the server simple
LOCAL_DEFAULT_MODEL = "whisper-1"  # whisper.cpp ignores the name; faster-whisper servers want a real one

# Codes for the languages the docs and the app offer. Any ISO 639-1 code works.
LANGUAGES = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "ar": "Arabic",
    "hi": "Hindi",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "ru": "Russian",
    "it": "Italian",
    "nl": "Dutch",
    "pl": "Polish",
    "tr": "Turkish",
    "uk": "Ukrainian",
}
_CODE = re.compile(r"^[a-z]{2,3}$")


def normalize_language(code: str | None) -> str:
    """ "es", "ES", "pt-BR", "pt_BR" -> "es", "es", "pt", "pt". "" or "auto" -> "".

    Whisper takes the bare ISO 639-1 code; the region only matters to the
    planner, which reads the same language either way."""
    raw = (code or "").strip().lower().replace("_", "-")
    if raw in {"", "auto", "detect"}:
        return ""
    base = raw.split("-", 1)[0]
    if not _CODE.match(base):
        raise ValueError(f"unknown language {code!r}: use an ISO 639-1 code such as es, fr or pt-BR, or auto")
    return base


def language_name(code: str | None) -> str:
    base = normalize_language(code)
    return LANGUAGES.get(base, base)


class STT(Protocol):
    name: str

    async def transcribe(self, pcm: bytes, rate: int) -> str: ...


def pcm_to_wav(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


class ServerTranscription:
    """A server on this computer that speaks /v1/audio/transcriptions."""

    def __init__(self, model: str, api_key: str | None, base_url: str, vendor: str = "openai-compatible", language: str = ""):
        self.model = model
        self.vendor = vendor
        self.name = f"{vendor}:{model}"
        self._key = api_key  # most local servers run without one
        self.base_url = base_url
        self.language = normalize_language(language)
        self.last_ms = 0.0
        self.last_request: dict[str, str] = {}  # form fields of the last call (tests, logs); never the key

    def form(self) -> dict[str, str]:
        data = {"model": self.model, "response_format": "json"}
        if self.language:
            data["language"] = self.language
        return data

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        t0 = time.perf_counter()
        data = self.form()
        self.last_request = data
        resp = await client(self.base_url).post(
            f"{self.base_url}/audio/transcriptions",
            headers={"authorization": f"Bearer {self._key}"} if self._key else {},
            data=data,
            files={"file": ("audio.wav", pcm_to_wav(pcm, rate), "audio/wav")},
            timeout=httpx.Timeout(30.0),
        )
        self.last_ms = (time.perf_counter() - t0) * 1000
        if resp.status_code >= 400:
            raise RuntimeError(f"STT HTTP {resp.status_code}: {_safe_error_text(resp.content, 200)}")
        return (resp.json().get("text") or "").strip()


class LocalURLError(ValueError):
    """The local speech-to-text URL is not a loopback address."""


def loopback_url(url: str) -> str:
    """The base URL if it points at this Mac's loopback interface, else raise.

    Only literal 127.0.0.0/8 or ::1 pass: a name such as "localhost" could be
    pointed elsewhere in /etc/hosts, and anything else would send the audio
    off the Mac."""
    try:
        u = httpx.URL(url)
    except Exception as exc:
        raise LocalURLError(f"bad local speech-to-text URL {url!r}") from exc
    if u.scheme not in {"http", "https"} or not u.host:
        raise LocalURLError(f"local speech-to-text URL must be http://127.0.0.1:PORT/v1, got {url!r}")
    try:
        ok = ipaddress.ip_address(u.host).is_loopback
    except ValueError:
        ok = False
    if not ok:
        raise LocalURLError(f"local speech-to-text must listen on 127.0.0.1 (this Mac only), got host {u.host!r}")
    if u.userinfo:
        raise LocalURLError("local speech-to-text URL must not carry a user name or password")
    return str(u).rstrip("/")


class LocalWhisper(ServerTranscription):
    """OpenAI-compatible transcription on a Whisper server bound to loopback.

    Audio stays on this Mac: the URL must be 127.0.0.1 or ::1, redirects are
    refused (never followed), proxy settings from the environment are ignored
    (a proxy would carry the audio off the Mac), and no key is sent."""

    def __init__(self, model: str, base_url: str, language: str = "", timeout_s: float = 60.0):
        super().__init__(model or LOCAL_DEFAULT_MODEL, None, loopback_url(base_url), LOCAL_VENDOR, language)
        self.timeout_s = timeout_s

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=httpx.Timeout(self.timeout_s, connect=2.0)
        )

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        from .sources import resample

        t0 = time.perf_counter()
        data = self.form()
        self.last_request = data
        wav = pcm_to_wav(resample(pcm, rate, LOCAL_RATE), LOCAL_RATE)
        url = f"{self.base_url}/audio/transcriptions"
        try:
            async with self._client() as c:
                resp = await c.post(url, data=data, files={"file": ("audio.wav", wav, "audio/wav")})
        except httpx.TransportError as exc:
            raise RuntimeError(
                f"no local speech-to-text server answers at {self.base_url} ({type(exc).__name__}). "
                "Start it as in docs/REFERENCE.md, Voice that stays on your Mac, or run: tantis doctor"
            ) from exc
        self.last_ms = (time.perf_counter() - t0) * 1000
        if resp.is_redirect or 300 <= resp.status_code < 400:
            raise RuntimeError(f"local speech-to-text answered with a redirect (HTTP {resp.status_code}); refused")
        if resp.status_code >= 400:
            raise RuntimeError(f"local STT HTTP {resp.status_code}: {_safe_error_text(resp.content, 200)}")
        return (resp.json().get("text") or "").strip()


async def probe_local(base_url: str, timeout_s: float = 1.0) -> str:
    """Does a local Whisper server answer? Plain words, never raises.

    Asks for a tiny GET (the model list when the server has one, else its
    front page); sends no audio. Same loopback, no-redirect, no-proxy rules."""
    try:
        base = loopback_url(base_url)
    except LocalURLError as exc:
        return f"REFUSED: {exc}"
    origin = str(httpx.URL(base).copy_with(path="/", query=None, fragment=None))
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=timeout_s) as c:
        for url in (f"{base}/models", origin):
            try:
                r = await c.get(url)
            except httpx.TransportError:
                return f"not running ({base})"
            if r.is_redirect:
                return f"REFUSED: {url} redirects elsewhere"
            if r.status_code < 400:
                return f"answers at {base}"
    return f"answers at {base} (HTTP {r.status_code} on GET; transcription not checked)"


class FakeSTT:
    def __init__(self, text: str = ""):
        self.text = text
        self.name = "fake"
        self.calls = 0

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        self.calls += 1
        # Partial transcripts grow with audio length, like a real recognizer.
        words = self.text.split()
        secs = len(pcm) / 2 / rate
        n = max(1, min(len(words), int(secs * 3)))
        return " ".join(words[:n])


def hears(config: Config) -> bool:
    """Whether a speech model is set that hears the microphone. Not for the scripted one of the tests."""
    return split_spec(config.stt)[0] != "fake"


def make_stt(spec: str, config: Config) -> STT:
    vendor, model = split_spec(spec)
    language = getattr(config, "stt_language", "")
    if vendor == "fake":
        return FakeSTT(model)
    if vendor == LOCAL_VENDOR:
        return LocalWhisper(model, config.base_url_unchecked(LOCAL_VENDOR), language)
    if vendor == "openai-compatible":
        return ServerTranscription(model, config.api_key(vendor), config.base_url(vendor), vendor, language)
    if is_local(spec):
        return LocalTranscription(spec, normalize_language(language))
    raise ValueError(f"unknown STT {spec!r}. Tantis turns speech into text on this computer only, for example parakeet:v3")
