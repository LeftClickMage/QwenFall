"""23 December, 23:11 to 23:15, the owner on a YouTube video: a question about it went to the solver, "skip to the secret
code" was searched for on YouTube, "play video" was "already playing", and "the video is not playing" was a video's name."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tantis import instant
from tantis.brain import solver
from tantis.brain import video_asks as va
from tantis.brain.videos import pick_for, wants_some_video
from tantis.server.session import Session
from tantis.wordings import not_playing, wants_play, without_ums

THINGS = {
    "Skip to the secret code at the end of the video.": "the secret code at the end",
    "Skip to the secret code in this video, corner key. Cold red door key.": "the secret code",
    "skip to the ad read": "the ad read",
    "can you skip ahead to the recipe please": "the recipe",
    "rewind to the joke about the cat": "the joke about the cat",
    "take me to the giveaway in this video": "the giveaway",
    "skip to Sam's first shot": "Sam's first shot",
}


@pytest.mark.parametrize("said", THINGS)
def test_skip_to_a_thing(said):
    ask = va.video_ask(said)
    assert ask.kind == "moment" and ask.loose and ask.thing == THINGS[said] and ask.late == ("at the end" in said)


@pytest.mark.parametrize(
    "said",
    ["skip the ad", "skip to the next video", "skip to the comments", "skip to 3:10", "skip to the middle", "Skip to the end of the video", "skip to the beginning",
     "go to the settings", "take me to the bank website", "go to the next tab", "skip to the next song", "go to the store", "skip to the last video", "go to my downloads folder",
     "skip to the secret code and write it in a note", "jump to the bottom of the page", "rewind to the start", "skip to the next chapter", "go to the giveaway"],
)  # fmt: skip
def test_no_thing_in_the_video(said):
    assert va.video_ask(said) is None


@pytest.mark.parametrize(
    "said",
    ["Play video.", "play the video", "play it", "start the video", "The video is not playing. Play the video.", "The video is not a plan, play the video.", "It's not playing",
     "the video isn't playing", "why is it not playing?", "why isn't the video playing", "it won't play", "you didn't play it", "the video stopped playing", "make it play"],
)  # fmt: skip
def test_play_and_that_it_does_not_play(said):
    assert wants_play(said) and not wants_some_video(said) and pick_for(said) is None


@pytest.mark.parametrize(
    "said",
    ["play the first video", "play music", "it's playing", "the video is playing", "play a video of cats", "play the video about cats", "is it playing", "he is not playing",
     "start the timer", "the team is not playing today", "stop playing", "don't play the video", "play it again", "play not playing by the band"],
)  # fmt: skip
def test_not_the_open_video(said):
    assert not wants_play(said) and not not_playing(said)


@pytest.mark.parametrize("said", ["find a cat video and play it", "Locate the second experiment and play it.", "open youtube and play the video", "if the video isn't playing, tell me",
    "text Sam that the video isn't playing", "write that the video is not playing", "play the video on my other screen", "it's stuck", "the printer is stuck", "YouTube is not working"])  # fmt: skip
def test_something_else_is_asked_or_meant(said):
    assert not wants_play(said)


def test_a_thousand_wordings():
    """By gemma4:26b, 23 December. "play" and "moment" as meant, and None: neither."""
    wrong = []
    for line in Path(__file__).with_name("data").joinpath("play_wordings.jsonl").read_text().splitlines():
        row = json.loads(line)
        said = without_ums(row["said"])
        now = instant.match(said, last_scroll=None, now=0.0, platform="macos", app="Safari")
        ask = va.video_ask(said)
        if now is not None:
            got = "play" if (now.kind, now.text) == ("video", "resume") else None
        else:
            got = "play" if wants_play(said) else "moment" if ask and ask.kind == "moment" else None
        if got != row["want"]:
            wrong.append((row["said"], got))
    assert not wrong


# ------------------------------------------------------------ the transcript
SAID = [(n * 6, f"we talk about shot {n} here and the code of the lights") for n in range(400)]
SAID[300] = (1800, "And use the promo code ck-ame show to get it half off.")
SAID[317] = (1902, "Somewhere else in this video, it's [music] a secret")
SAID[318] = (1908, "code. If you figure out that code, you can type it in.")
ABOUT = "Go to https://lamp.example.com/ and use the coupon code CK-GAMESHOW to grab Lamp Two for its beta price!"


def answered(ask, *replies):
    asked, left = [], list(replies)

    async def reply(_p, prompt, *_a, **_k):
        asked.append(prompt)
        return left.pop(0) if left else "none"

    old, va._ask = va._ask, reply
    try:
        return asyncio.run(va.from_transcript(None, SAID, ask)), asked
    finally:
        va._ask = old


@pytest.mark.parametrize("said", [s for s in THINGS if "secret" in s] + ["skip to the secret codes"])
def test_the_words_themselves_are_found_without_a_model(said):
    assert answered(va.video_ask(said)) == ("31:42", [])


def test_other_words_are_for_the_model_from_the_end_when_it_is_said_so():
    at, asked = answered(va.video_ask("skip to the giveaway at the end of the video"), "39:54")
    assert at == "39:54" and "\n39:54 " in asked[0] and "\n0:06 " not in asked[0]
    _, asked = answered(va.video_ask("skip to the giveaway"))
    assert "\n0:06 " in asked[0] and len(asked) > 1


def test_a_question_is_asked_of_the_lines_with_its_words_and_codes_are_spelled_as_written():
    ask = va.video_ask("What is the promo code in this video?")
    ask.about = ABOUT
    said, asked = answered(ask, "It is CK-GAMESHOW.")
    assert said == "It is CK-GAMESHOW." and len(asked) == 1
    assert "promo code CK-GAMESHOW to get it half off" in asked[0] and "shot 5 " not in asked[0] and "coupon code CK-GAMESHOW" in asked[0]


def test_what_those_lines_do_not_answer_is_asked_of_all_of_it():
    ask = va.video_ask("What is the promo code in this video?")
    said, asked = answered(ask, "none", "It is half off.", "none", "none", "It is half off.")
    assert len(asked) > 3 and "shot 5 " in asked[1]


def test_only_a_code_is_respelled():
    assert va.respelled("with ck-ame show, or ck game show, it is half off", ABOUT) == "with CK-GAMESHOW, or CK-GAMESHOW, it is half off"
    assert va.respelled("the game show came back", ABOUT) == "the game show came back"
    assert va.respelled("the game show", "see https://x.example.com/ABCDEF for more") == "the game show"


def test_what_its_maker_wrote_under_it():
    page = ["Skip navigation", "A lamp show", "936K views", "3d ago", "Go to", "https://lamp.example.com/", "and use the coupon code CK-GAMESHOW for it", "\u2026", "more", "Comments", "nice one"]
    assert va.description(page) == "Go to https://lamp.example.com/ and use the coupon code CK-GAMESHOW for it"
    assert va.description(["Comments", "nice one"]) == ""


# --------------------------------------------------------------- the session
def button(title):
    return {"role": "AXButton", "title": title, "x": 30, "y": 600, "w": 40, "h": 40, "enabled": True}


def session(controls, buttons=()):
    async def seen(_frame):
        return controls

    async def text():
        return [["words"], list(buttons)]

    me = SimpleNamespace(ring=SimpleNamespace(newest=lambda: SimpleNamespace(seq=1)), capabilities={"ax.query"}, local=False, controls=seen, page_text=text, solved=False, cfg=SimpleNamespace(solver="x", provider="x"))
    me.player_here = lambda below=False: Session.player_here(me, below)
    return me


@pytest.mark.parametrize("controls, buttons, here, below", [
    ([button("Play (k)")], [], True, True), ([button("Pause keyboard shortcut k")], [], True, True), ([button("Search")], ["Play (k)"], False, True), ([button("Search")], ["Share"], False, False),
])  # fmt: skip
def test_a_player_is_on_the_page(controls, buttons, here, below):
    me = session(controls, buttons)
    assert asyncio.run(me.player_here()) is here and asyncio.run(me.player_here(below=True)) is below


@pytest.mark.parametrize("app, player, solves", [("Zen", True, False), ("Safari", True, False), ("Safari", False, True), ("Preview", True, True)])
def test_a_question_about_the_open_video_is_no_problem_to_solve(monkeypatch, app, player, solves):
    async def problem(*_a):
        return True

    async def make(*_a, **_k):
        return object()

    monkeypatch.setattr(solver, "is_problem", problem)
    monkeypatch.setattr(solver, "make", make)
    me = session([button("Play (k)")] if player else [])
    b = SimpleNamespace(revising=False, frontmost_app=lambda: app, provider=None, hints=[], solve_with=lambda *_a: None, cfg=SimpleNamespace(guide=False))
    me.mode = "drive"
    assert asyncio.run(Session.check_problem(me, b, "What is the secret code for the Corner Key 2.0 in this video?")) is solves


@pytest.mark.parametrize("app, controls, want", [("Zen", [button("Play (k)")], "resume"), ("Safari", [button("Pause (k)")], "resume"), ("Safari", [button("Search")], None), ("Finder", [button("Play")], None)])
@pytest.mark.parametrize("said", ["Play video.", "The video is not playing. Play the video."])
def test_the_open_video_is_played(monkeypatch, said, app, controls, want):
    class Planned(Exception):
        pass

    def planned(*_a):
        raise Planned

    me = session(controls)
    me.__dict__.update(mode="drive", routines=[], target_app=None, private_capture=False, platform="macos", last_scroll=None, last_press=None, files_latest=False, state={"frontmost_app": app}, idle=lambda: True,
        clock=SimpleNamespace(now=lambda: 1.0), validate_mode=lambda _m: None, skips_again=lambda _t: None, file_steps=lambda _t: None, something_kept=lambda: False, has_files=lambda: False, revised=lambda _t: None, form_fresh=False, form_waits=lambda: False, window_wanted=lambda *_: None, as_meant=lambda text, _mode: (text, None), cfg=SimpleNamespace(provider="fake:x"), scripted_ok=planned)  # fmt: skip
    me.start_instant = lambda _text, intent, *_a, **_k: intent
    if want is None:
        with pytest.raises(Planned):
            asyncio.run(Session.start(me, said, user=True))
    else:
        assert asyncio.run(Session.start(me, said, user=True)) == instant.Intent("video", text=want)
