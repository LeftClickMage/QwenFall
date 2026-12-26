"""Wordings by gemma4:26b, 26 December: like, dislike, unlike, a new comment, a channel by its name, several websites, a video
that was not watched yet, where the transcript is; and look-alikes ("not_...") that are none of it."""

import json
from pathlib import Path

from qwenfall import instant
from qwenfall.brain import comments, pages, sources, unwatched, video_asks
from qwenfall.wordings import without_ums


def meant(said: str) -> set[str]:
    said, out = without_ums(said), set()
    now = instant.match(said, last_scroll=None, now=0.0, platform="macos", app="Safari")
    if now is not None and now.kind == "video" and now.text in ("like", "dislike", "unlike", "undislike"):
        out.add(now.text)
    asks = {
        "comment": comments.new_comment, "channel": pages.named_channel, "several": sources.wants_several,
        "unwatched": unwatched.without_the_wish, "hint": video_asks.points_to_transcript,
    }  # fmt: skip
    return out | {what for what, asked in asks.items() if asked(said)}


def test_three_thousand_wordings():
    wrong = []
    for line in Path(__file__).with_name("data").joinpath("dec26_wordings.jsonl").read_text().splitlines():
        row = json.loads(line)
        want, got = row["want"], meant(row["said"])
        if want.startswith("not_"):
            no = {"like", "dislike", "unlike", "undislike"} if want == "not_like" else {want[4:]}
            if got & no:
                wrong.append((row["said"], got))
        elif want not in got:
            wrong.append((row["said"], got))
    assert not wrong


def test_a_like_with_a_reason_is_a_like():
    assert meant("Give this video a thumbs down because it is misleading.") == {"dislike"}
    assert meant("Remove the like I just gave to this video") == {"unlike"}
    assert "like" not in meant("Like this video and subscribe")
