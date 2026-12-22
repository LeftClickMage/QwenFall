"""A second, closer look at a click that did nothing.

A vision model that misses a control misses it again when it is shown the same
picture: it writes the same point. So before a click goes to a spot where one
already did nothing, the model gets the part of the newest screenshot around
that spot, enlarged, and says where in it the control is.

Never for a first click: Ollama scales every picture of a Qwen3-VL up to a
megapixel, so a small cut-out takes as long as the whole screen.
"""

from __future__ import annotations

import asyncio
import copy
import re
from io import BytesIO

from PIL import Image

from ..commands import GRID, NORM1000
from ..types import Frame, Message

PART = 0.5  # of the frame's width and height
TIMEOUT_S = 30.0  # a model on this Mac held to half of the GPU needs its time

PROMPT = """Task: {task}
Steps so far: {steps}

This picture is a part of the screen, enlarged. The next step is a click on a control in it. A click at {x} {y} in this picture did nothing: that is not on the control.
Find the control that step needs: the button, switch, checkbox, icon, link or field itself, not the text beside it. Reply with only the X Y of its centre, {unit}. If it is not in this picture, reply none."""


def part_of(frame: Frame, x: int, y: int) -> tuple[int, int, int, int]:
    """The cut-out around X Y, moved inside the frame: left, top, width, height."""
    w, h = max(1, round(frame.width * PART)), max(1, round(frame.height * PART))
    left = min(max(0, x - w // 2), frame.width - w)
    top = min(max(0, y - h // 2), frame.height - h)
    return left, top, w, h


def read_point(reply: str, w: int, h: int) -> tuple[float, float] | None:
    """X Y from the reply, as fractions of a picture `w` by `h`; None without one in it."""
    reply = reply.replace("point_2d", "")  # its 2 is no coordinate
    m = re.search(r"(-?\d+(?:\.\d+)?)\D{1,6}?(-?\d+(?:\.\d+)?)", reply)
    if m is None:
        return None
    fx, fy = float(m[1]) / w, float(m[2]) / h
    return (fx, fy) if 0 <= fx <= 1 and 0 <= fy <= 1 else None


async def look_closer(
    provider, space: str, task: str, steps: str, frame: Frame, x: int, y: int
) -> tuple[int, int] | None:
    """Where the control is, in `frame`'s pixels. None: not near X Y, or no answer."""
    left, top, w, h = part_of(frame, x, y)
    with Image.open(BytesIO(frame.jpeg)) as im:
        part = im.convert("RGB").crop((left, top, left + w, top + h))
    buf = BytesIO()
    part.save(buf, "JPEG", quality=85)
    cut = Frame(buf.getvalue(), w, h, frame.t, seq=frame.seq, label="closer look")
    gw, gh = (GRID, GRID) if space == NORM1000 else (w, h)
    unit = "on a 0-1000 grid over this picture" if space == NORM1000 else f"in pixels of this {w}x{h} picture"
    at = dict(x=round((x - left) * gw / w), y=round((y - top) * gh / h))
    prompt = PROMPT.format(task=task, steps=steps or "none", unit=unit, **at)
    if getattr(provider, "brief", False):
        prompt += '\nWrite it as JSON: {"point_2d": [x, y]}'
    reply = ""
    provider = copy.copy(provider)  # the planner's reply may still be coming in: its clocks stay its own
    async with asyncio.timeout(TIMEOUT_S):
        async for chunk in provider.stream([Message("user", prompt)], images=[cut], max_tokens=48):
            reply += chunk
    point = read_point(reply, gw, gh)
    if point is None:
        return None
    return min(frame.width - 1, round(left + point[0] * w)), min(frame.height - 1, round(top + point[1] * h))
