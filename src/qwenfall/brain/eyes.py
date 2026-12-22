"""A second, small model that only finds things on the screen (config
`click_model`).

The planner says what to click, and this model says where that is. Pointing
models of 2B are far better at it than planners twice their size and answer in
a fraction of a second, and they need not understand the task.

It knows only the words the planner wrote for the control. On a page with six
"Add to cart" buttons those have to say which one, so the prompt asks for that.
"""

from __future__ import annotations

import asyncio
import copy

from ..commands import GRID
from ..types import Frame, Message
from .zoom import read_point

TIMEOUT_S = 8.0  # then the planner's own point stands
# Used without a setting when a small planner runs on this Mac and Ollama has
# it. On a quiz page Qwen3.5 4B missed Submit by 30-50 px every time, and this
# one hit every control it was asked for, in about 0.1 s (17 December 2026).
POINTER = "lfm3-vl:2b"
_installed: dict[str, set[str]] = {}
PROMPT = "Click on {name}. Reply with the click point only, as x, y."


async def find(provider, name: str, frame: Frame) -> tuple[int, int] | None:
    """Where `name` is, in `frame`'s pixels; None without an answer."""
    reply = ""
    provider = copy.copy(provider)  # its clocks stay its own
    prompt = PROMPT.format(name=" ".join(name.split())[:120])
    try:
        async with asyncio.timeout(TIMEOUT_S):
            async for chunk in provider.stream([Message("user", prompt)], images=[frame], max_tokens=32):
                reply += chunk
    except Exception:
        return None
    point = read_point(reply, GRID, GRID)
    if point is None:
        return None
    return min(frame.width - 1, round(point[0] * frame.width)), min(frame.height - 1, round(point[1] * frame.height))


def local_pointer(planner) -> str:
    """The pointing model for `planner`, as a provider spec: POINTER when the
    planner is a small model on this Mac's Ollama (it reads the short prompt,
    whose clicks carry a label) and Ollama has it; else ""."""
    from urllib.parse import urlsplit

    base = getattr(planner, "base_url", "") or ""
    if not getattr(planner, "brief", False) or urlsplit(base).hostname not in ("localhost", "127.0.0.1", "::1"):
        return ""
    root = base.rstrip("/").removesuffix("/v1")
    if root not in _installed:
        try:
            import httpx

            tags = httpx.get(f"{root}/api/tags", timeout=1.0).json().get("models", [])
            _installed[root] = {m.get("name", "") for m in tags}
        except Exception:
            return ""  # asked again next time: Ollama may be starting
    names = _installed[root]
    return f"ollama:{POINTER}" if POINTER in names or f"{POINTER}:latest" in names else ""
