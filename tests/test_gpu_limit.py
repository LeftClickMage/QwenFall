"""The model's share of the GPU (gpu_limit.py)."""

import io

import pytest
from PIL import Image

from qwenfall.config import Config, load_config
from qwenfall.gpu_limit import MAX_PAUSE_S, Pacer, is_model_process
from qwenfall.providers.openai_compatible import LOOK_PIXELS, create, shrink
from qwenfall.types import Frame


@pytest.mark.parametrize("share", [0.25, 0.5, 0.75])
def test_a_busy_model_is_held_to_its_share(share):
    p, used, hold = Pacer(share), 0.0, False
    for _ in range(1000):
        gpu = 0.0 if hold else 0.02
        used += gpu
        hold = p.step(0.02, gpu)
    assert used / 20 == pytest.approx(share, abs=0.03)


def test_a_light_model_is_never_held_and_no_pause_is_endless():
    p = Pacer(0.5)
    assert not any(p.step(0.02, 0.005) for _ in range(500))
    assert p.step(0.02, 1000)
    for _ in range(int(MAX_PAUSE_S / 0.02) + 2):
        held = p.step(0.02, 0)
    assert not held


@pytest.mark.parametrize(
    ("command", "yes"),
    [
        ("/Applications/Ollama.app/Contents/Resources/llama-server --model /x/.ollama/models/blobs/a", True),
        ("/opt/homebrew/bin/ollama runner --model /x", True),
        ("/opt/homebrew/bin/ollama serve", False),
        ("/Applications/Ollama.app/Contents/MacOS/Ollama", False),
        ("/usr/local/bin/llama-server --model /mine.gguf", False),
        ("/Applications/Safari.app/Contents/MacOS/Safari", False),
    ],
)
def test_only_ollamas_model_process_is_paced(command, yes):
    assert is_model_process(command) is yes


def test_only_ollama_on_this_mac_is_limited(monkeypatch):
    monkeypatch.setattr("sys.platform", "darwin")
    model = "qwen3-vl:8b-instruct"
    assert create(model, Config(), vendor="ollama").gpu.percent == 50
    assert create(model, Config(gpu_limit=100), vendor="ollama").gpu is None
    assert create(model, Config(base_urls={"ollama": "https://gpu.example.com/v1"}), vendor="ollama").gpu is None


@pytest.mark.parametrize("bad", [0, 4, 101])
def test_a_senseless_limit_is_refused(bad, tmp_path):
    path = tmp_path / "c.toml"
    path.write_text(f"gpu_limit = {bad}\n")
    with pytest.raises(ValueError):
        load_config(path)


def test_big_pictures_are_made_smaller_for_a_local_grid_model():
    buf = io.BytesIO()
    Image.new("RGB", (1512, 982)).save(buf, "JPEG")
    small = shrink(Frame(buf.getvalue(), 1512, 982, 0.0, seq=7))
    assert small.width * small.height <= LOOK_PIXELS and small.seq == 7
    assert small.width / small.height == pytest.approx(1512 / 982, abs=0.01)
    assert Image.open(io.BytesIO(small.jpeg)).size == (small.width, small.height)
    same = Frame(b"x", 1280, 831, 0.0)
    assert shrink(same) is same


# The owner, 21 December: the CPU too, at the same share of all the cores --------
def cpu_share(share, cores, cpu_per_s):
    p, used, hold = Pacer(share, cores), 0.0, False
    for _ in range(5000):  # 100 s
        cpu = 0.0 if hold else cpu_per_s * 0.02
        used += cpu
        hold = p.step(0.02, 0.0, cpu)
    return used / 100


def test_the_cpu_is_held_to_its_share_of_all_cores():
    assert cpu_share(0.5, 14, 14.0) == pytest.approx(7.0, rel=0.05)  # all 14 cores busy: 7 cores' worth
    assert cpu_share(0.5, 14, 2.0) == pytest.approx(2.0)  # under its share: never held


def test_gpu_or_cpu_over_its_share_holds():
    p = Pacer(0.5, 14)
    assert p.step(0.02, 1000, 0.0) and Pacer(0.5, 14).step(0.02, 0.0, 1000)
    assert not Pacer(0.5, 14).step(0.02, 0.005, 0.05)


def test_the_cpu_clock_counts_this_process():
    import os
    import time

    from qwenfall.gpu_limit import CpuClock

    c = CpuClock()
    before, started = c.seconds([os.getpid()]), time.process_time()
    sum(i * i for i in range(2_000_000))
    assert c.seconds([os.getpid()]) - before == pytest.approx(time.process_time() - started, abs=0.02)
