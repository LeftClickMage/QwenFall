"""How long the brain's own parts of a command take, without a screen, a model or the network.

    PYTHONPATH=src .venv/bin/python scripts/bench_parts.py            # routing and the picture for the model
    PYTHONPATH=src .venv/bin/python scripts/bench_parts.py --speech   # also speech to text (the installed model, macOS `say`)
    PYTHONPATH=src .venv/bin/python scripts/bench_parts.py --history  # also the step times of your own tasks: times only

bench_speed.py stands in for speech to text and the model; this one times what that one leaves out.
"""

from __future__ import annotations

import argparse
import glob
import json
import random
import subprocess
import tempfile
import time
import wave
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from tantis import instant
from tantis.providers import openai_compatible
from tantis.types import Frame

DATA = Path(__file__).resolve().parent.parent / "tests" / "data"


def show(name: str, ms: list[float]) -> None:
    ms = sorted(ms)
    at = lambda q: ms[int(q * (len(ms) - 1))]  # noqa: E731
    print(f"{name:44s} n {len(ms):6d}  median {at(0.5):8.2f} ms  p90 {at(0.9):8.2f}  p99 {at(0.99):8.2f}")


def timed(call) -> float:
    began = time.perf_counter()
    call()
    return (time.perf_counter() - began) * 1000


def routing() -> None:
    said = []
    for path in sorted(glob.glob(str(DATA / "*.jsonl"))):
        for line in Path(path).read_text().splitlines():
            entry = json.loads(line)
            said.append(entry.get("said") or entry.get("text") or entry.get("request") or "")
    said = list(dict.fromkeys(s for s in said if isinstance(s, str) and s))
    instant.match("scroll down", platform="macos", app="Safari")  # what is loaded once
    show("routing: instant.match, per request", [timed(lambda s=s: instant.match(s, platform="macos", app="Safari")) for s in said])


def picture() -> None:
    """One step of a task asks for the small picture twice: read ahead, then sent."""
    r = random.Random(1)
    frames = []
    for _ in range(15):
        im = Image.new("RGB", (1512, 982), "white")
        draw = ImageDraw.Draw(im)
        for _ in range(600):
            draw.text((r.randrange(1500), r.randrange(970)), "Search Open Save Item", fill=(r.randrange(200), 0, 0))
        out = BytesIO()
        im.save(out, "JPEG", quality=80)
        frames.append(Frame(out.getvalue(), 1512, 982, 0.0, meta={}))
    show("picture for the model, per step (2 asks)", [timed(lambda f=f: (openai_compatible.shrink(f), openai_compatible.shrink(f))) for f in frames])


def speech() -> None:
    from tantis.audio import local_speech

    model = local_speech.Model(local_speech.DEFAULT)
    with tempfile.TemporaryDirectory() as folder:
        for words in ("scroll down", "open Spotify", "write me a summary about the history of jazz in Google Docs"):
            path = f"{folder}/a.wav"
            subprocess.run(["say", "-o", path, "--data-format=LEI16@24000", words], check=True)
            with wave.open(path) as w:
                pcm = w.readframes(w.getnframes())
            model.transcribe(pcm, 24000)
            show(f"speech to text, {len(pcm) / 48000:.1f} s of speech", [timed(lambda pcm=pcm: model.transcribe(pcm, 24000)) for _ in range(5)])


def history() -> None:
    path = Path.home() / "Library/Application Support/Tantis/history.json"
    if not path.exists():
        return print("no history")
    steps = [s for task in json.loads(path.read_text()) for s in task.get("steps", [])]
    for key, what in (("see", "age of the picture"), ("think", "the model"), ("act", "sending"), ("app", "the app does it"), ("check", "until it shows")):
        if times := [s[key] for s in steps if isinstance(s.get(key), (int, float))]:
            show(f"your steps: {what}", times)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--speech", action="store_true")
    ap.add_argument("--history", action="store_true")
    args = ap.parse_args()
    routing()
    picture()
    if args.speech:
        speech()
    if args.history:
        history()
