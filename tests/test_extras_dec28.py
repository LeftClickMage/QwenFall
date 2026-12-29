"""28 December 2026: things next to what Tantis did already. Keys of browsers and macOS, and the next song. Made-up runs of macOS: nothing is locked or skipped here."""

import asyncio
from types import SimpleNamespace

import pytest

from tantis import instant, media


def keys(said, app="Safari"):
    found = instant.match(said, platform="macos", app=app)
    return "+".join(found.keys) if found and found.kind == "press" else None


@pytest.mark.parametrize(
    ("said", "safari", "zen"),
    [("go to the address bar", "cmd+l", "cmd+l"), ("show my history", "cmd+y", "cmd+shift+h"), ("print this page", "cmd+p", "cmd+p"),
     ("open reader view", "cmd+shift+r", "cmd+alt+r"), ("reader mode", "cmd+shift+r", "cmd+alt+r"), ("exit reader view", "cmd+shift+r", "cmd+alt+r")],
)  # fmt: skip
def test_browser_keys(said, safari, zen):
    assert keys(said) == safari and keys(said, "Zen") == zen and keys(said, "Notes") is None


def test_an_engine_without_the_key_is_left_to_the_model():
    assert keys("open reader view", "Google Chrome") is None


@pytest.mark.parametrize(
    ("said", "combo"),
    [("take a screenshot", "cmd+shift+3"), ("screenshot my screen", "cmd+shift+3"), ("take a screenshot of a region", "cmd+shift+4"),
     ("take a screenshot of part of the screen", "cmd+shift+4"), ("lock my mac", "cmd+control+q"), ("lock the screen", "cmd+control+q")],
)  # fmt: skip
def test_the_macs_own_keys(said, combo):
    assert keys(said, "Notes") == combo and instant.match(said, platform="linux", app="Notes") is None


@pytest.mark.parametrize(
    "said",
    ["open the last screenshot", "send the screenshot to Nora", "show me my screenshots", "lock the file", "lock the screen rotation", "print the report on my desktop",
     "print", "what is in my history", "open my history notes", "research the history of jazz", "open the search bar", "the reader view is broken"],
)  # fmt: skip
def test_look_alikes(said):
    assert keys(said) not in ("cmd+l", "cmd+y", "cmd+p", "cmd+shift+r", "cmd+shift+3", "cmd+shift+4", "cmd+control+q")


@pytest.mark.parametrize(
    ("said", "want"),
    [("next song", ("next track", "")), ("skip this song", ("next track", "")), ("previous track", ("previous track", "")), ("go back a song", ("previous track", "")),
     ("pause the music", ("pause", "")), ("pause spotify", ("pause", "Spotify")), ("resume the music", ("play", "")), ("can you skip this song please", ("next track", "")),
     ("next song on apple music", ("next track", "Music"))],
)  # fmt: skip
def test_songs(said, want):
    assert media.asked(said) == want


@pytest.mark.parametrize("said", ["next video", "play some music", "play the song Believer", "skip the ad", "next tab", "what song is this", "pause the video", "open spotify", "write a song", "skip"])
def test_not_a_song(said):
    assert media.asked(said) is None


def player(states):
    ran = []

    def run(cmd, **_kw):
        if cmd[0].endswith("pgrep"):
            return SimpleNamespace(returncode=0 if cmd[2] in states else 1)
        ran.append(cmd[2])
        name = cmd[2].split('"')[1]
        return SimpleNamespace(returncode=0, stdout=states[name] if "player state" in cmd[2] else "")

    return run, ran


def test_only_a_player_that_is_running_and_in_that_state():
    run, ran = player({"Spotify": "paused", "Music": "playing"})
    assert media.change("next track", run=run) == "Skipped to the next song" and ran[-1] == 'tell application "Music" to next track'
    run, ran = player({"Spotify": "paused"})
    assert media.change("next track", run=run) == "" and not any("next" in r for r in ran)
    assert media.change("play", run=run) == "Playing the music"
    run, ran = player({})
    assert media.change("pause", run=run) == "" and ran == []  # nothing is started


def test_without_a_player_the_request_is_planned(monkeypatch):
    seen = []

    async def quiet(*_a, **_k):
        pass

    async def plan(*_a):
        seen.append("planned")

    monkeypatch.setattr(media, "change", lambda *_: "")
    s = SimpleNamespace(publish_tasks=quiet, label=quiet, plan=plan, local=False)
    asyncio.run(media.or_plan(s, None, SimpleNamespace(id=1), ("next track", ""), None))
    assert seen == ["planned"]


def test_a_player_is_ready_only_in_the_state_that_can_be_changed():
    run, ran = player({"Spotify": "paused"})
    assert media.ready("play", run=run) and not media.ready("pause", run=run) and not media.ready("play", "Music", run=run)
    assert all("player state" in r for r in ran)  # it only looks


@pytest.mark.parametrize("said, paused, goes", [("resume the music", True, "music"), ("resume the music", False, "video"), ("resume the video", True, "video"), ("pause the song", True, "music")])
def test_the_song_that_is_paused_before_the_video_on_the_page(monkeypatch, said, paused, goes):
    from test_point_dec28 import Client, planner_brain, seen, session

    went = []

    async def player_job(*_a):
        went.append("music")

    async def run():
        s = session(Client(seen(app="Safari")), front="Safari")
        s.mode, s.scripted_ok = "drive", lambda *_a: True
        s.brain = lambda *a, **k: planner_brain()
        s.start_instant = lambda text, intent, *a, **k: went.append(intent.kind)
        monkeypatch.setattr(media, "ready", lambda *_a: paused)
        monkeypatch.setattr(media, "or_plan", player_job)
        monkeypatch.setattr("tantis.server.session.sys.platform", "darwin")
        await s.start(said, user=True)
        if s.job:
            await s.job
        await s.close()

    asyncio.run(run())
    assert went == [goes]
