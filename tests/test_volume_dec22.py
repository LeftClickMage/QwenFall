""" "Volume ___" (volume.py). The owner, 22 December: volume 10, volume 100% and volume full are the loudest."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall import instant, volume
from test_server import client, send, until


@pytest.mark.parametrize(
    "said, want",
    [
        ("Volume 10.", "=100"), ("Volume 100%", "=100"), ("Volume full.", "=100"), ("volume max", "=100"),
        ("Volume 100", "=100"), ("Volume ten", "=100"), ("volume one hundred percent", "=100"), ("Full volume!", "=100"),
        ("Volume half.", "=50"), ("Volume 5", "=50"), ("volume fifty", "=50"), ("Volume in between.", "=50"),
        ("Volume inbetween", "=50"), ("volume in-between", "=50"), ("Volume medium", "=50"), ("Volume small.", "=25"),
        ("Volume low", "=25"), ("volume loud", "=75"), ("Volume, 7.", "=70"), ("Volume: 7", "=70"),
        ("Volume 10%", "=10"), ("volume 1", "=10"), ("volume 1%", "=1"), ("Volume 2.5", "=25"), ("volume 11", "=11"),
        ("volume seventy-five percent", "=75"), ("volume seventy five", "=75"), ("Volume 3 out of 10", "=30"),
        ("Volume 0", "=0"), ("volume zero", "=0"), ("Volume to.", "=20"), ("Volume to 4", "=40"), ("Volume for", "=40"),
        ("volume at 30%", "=30"), ("Set the volume to 40 percent", "=40"), ("set my computer's volume to half", "=50"),
        ("turn the volume down to 20", "=20"), ("Turn the volume all the way up", "=100"),
        ("volume between 3 and 5", "=40"), ("Volume between half and full", "=75"),
        ("Hey QwenFall, volume 30 please.", "=30"), ("Can you turn the volume up?", "+10"),
        ("volume up", "+10"), ("Volume down a bit", "-5"), ("volume a little louder", "+5"), ("volume up a lot", "+25"),
        ("turn down the volume", "-10"), ("Turn it up", "+10"), ("turn it down a little", "-5"), ("louder", "+10"),
        ("raise the volume by 20 percent", "+20"), ("volume up by 2", "+20"), ("volume up by 10", "+10"),
        ("lower the volume to 3", "=30"), ("volume mute", "mute"), ("volume off", "mute"), ("mute my computer", "mute"),
        ("unmute the volume", "unmute"), ("turn the sound off", "mute"), ("volume on", "unmute"),
    ],
)  # fmt: skip
def test_what_is_asked(said, want):
    assert instant.match(said, platform="macos", app="Safari") == instant.Intent("volume", text=want)


@pytest.mark.parametrize(
    "said",
    [
        "Volume", "Volume 200", "volume 110%", "volume -5 dollars", "Find the volume of the sphere", "volume of a cone",
        "Set the volume to 5 and play music", "Open volume 3", "volume 3 of the encyclopedia", "sound good", "audio low",
        "What is the volume?", "Turn it in", "turn up the brightness", "half", "Read volume 2", "volume up by 500",
    ],
)  # fmt: skip
def test_what_is_not(said):
    got = instant.match(said, platform="macos", app="Safari")
    assert got is None or got.kind != "volume"


def test_the_video_keeps_its_own_mute_and_other_systems_have_none():
    assert instant.match("mute the video", platform="macos", app="Safari") == instant.Intent("video", text="mute")
    assert instant.match("volume 5", platform="windows") is None


def test_what_macos_is_told(monkeypatch):
    ran, says = [], ["50 false\n"]

    def run(args, **_kw):
        ran.append(args[-1])
        return SimpleNamespace(stdout=says[-1], returncode=0)

    monkeypatch.setattr(volume.subprocess, "run", run)
    assert volume.change("=50") == "Volume 50%" and "set volume output volume 50 without output muted" in ran[-1]
    assert volume.change("-5") == "Volume 50%" and "v + (-5)" in ran[-1]
    says.append("50 true\n")
    assert volume.change("mute") == "Muted" and "output muted true" in ran[-1]
    for nothing in ("none\n", ""):
        says.append(nothing)
        with pytest.raises(volume.VolumeError):
            volume.change("=50")


@pytest.mark.parametrize("mode, sets", [("drive", ["=50"]), ("dry-run", [])])
def test_in_a_session(monkeypatch, mode, sets):
    did = []
    monkeypatch.setattr("qwenfall.server.session.sys.platform", "darwin")
    monkeypatch.setattr(volume, "change", lambda want: did.append(want) or "Volume 50%")

    async def go():
        async with client(mode, platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text="Volume half.")
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    assert asyncio.run(go()) == ("Volume 50%" if sets else "Dry run, the volume was not changed")
    assert did == sets
