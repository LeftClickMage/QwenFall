"""20 December: "summarize this video" was answered from one picture of it. Gemini behind YouTube's Ask button is asked now, else the transcript is read."""

import asyncio
from types import SimpleNamespace

import pytest

from tantis import instant
from tantis.brain import steps, video_asks as va
from tantis.commands import NORM1000, parse_line
from tantis.skips import pressed
from tantis.types import Frame
from test_failed_runs_dec19 import _live, _screen_moves_after_each_action, as_brain_host, hunt

LIVE = "Can you go through this video and summarize everything? And put that summary into a note?"


@pytest.mark.parametrize(
    "said, kind, note, after",
    [
        (LIVE, "summary", True, False),
        ("And summarize everything.", "summary", False, False),
        ("Summarize this video.", "summary", False, False),
        ("Can you give me a quick summary of the video please?", "summary", False, False),
        ("what are the key points of this video", "summary", False, False),
        ("tldr", "summary", False, False),
        ("Give me the main takeaways", "summary", False, False),
        ("Find MrBeast's latest video and summarize it", "summary", False, True),
        ("What is this video about?", "question", False, False),
        ("what's it about", "question", False, False),
        ("What does he say about the battery?", "question", False, False),
        ("Does she mention the price in the video?", "question", False, False),
        ("When does he talk about the camera", "question", False, False),
        ("Skip to the part where he opens the box", "moment", False, False),
        ("Can you take me to the part about the camera?", "moment", False, False),
        ("On the YouTube video on my screen, how much money did he buy the camera for?", "question", False, False),
        ("In this video, what lens is she using?", "question", False, False),
        ("Can you skip to where the answer is given?", "moment", False, False),
        ("Can you uh skip to where Mr. Beast talks about the cameras he uses?", "moment", False, False),
        ("jump to when she opens the box", "moment", False, False),
    ],
)
def test_what_is_about_the_video(said, kind, note, after):
    a = va.video_ask(said)
    assert (a.kind, a.note, a.after, a.loose) == (kind, note, after, False)


def test_a_follow_up_about_him_is_about_the_video_if_one_is_open():
    """20 December: asked right after a summary, this went to a Google search."""
    a = va.video_ask("Can you find out how much money he bought this camera for?")
    assert (a.kind, a.loose, a.question) == (
        "question",
        True,
        "How much money he bought this camera for? Answer in a concise way.",
    )
    a = va.video_ask("On the YouTube video on my screen, how much money did he buy the camera for?")
    assert a.question == "How much money did he buy the camera for? Answer in a concise way."
    assert va.video_ask("Who is the first person to walk on the moon?") is None
    assert va.video_ask("What did he say in his email?") is None


@pytest.mark.parametrize(
    "said",
    [
        "Find me a YouTube video about a summary of the Odyssey movie and play it.",
        "Summarize this page", "summarize this article", "Summarize my last email", "Summarize the history of Rome",
        "Skip to five minutes in the video", "Pause the video", "Play the video", "Find me a funny video",
        "So I'm watching a video right now about Hoytema and I'm trying to find out if he does all the cinematography for Nolan",
        "What is two plus two?", "Can you delete the comment that says this video is hilarious?", "Who's the first creator of the MacBook?",
        "Look up the weather and put a summary in a new note",
        "Go to where the comments are", "Skip to about five minutes",
    ],
)  # fmt: skip
def test_what_is_not(said):
    assert va.video_ask(said) is None


def test_gemini_gets_the_owners_words():
    assert va.video_ask(LIVE).question == "summarize video in a concise way"
    assert (
        va.video_ask("Can you tell me what he says about the battery and put it in a note?").question
        == "Tell me what he says about the battery? Answer in a concise way."
    )


SIDE = ["12:04", "A video at the side", "3:10", "Another", "45:00", "A third", "8:21", "One more"]
CHAPTERS = ["0:00", "Intro", "2:10", "The test", "5:45", "The result", "9:00", "The end"]
LINES = [x for i in range(40) for x in (f"{i * 4 // 60}:{i * 4 % 60:02}", f"these are the words number {i}")]


def test_the_transcript_among_other_times():
    said = va.transcript([*SIDE, *CHAPTERS, "Transcript", *LINES, "Comments", *SIDE], [])
    assert len(said) == 40 and said[0] == (0, "these are the words number 0") and said[-1][0] == 156
    assert va.transcript([*SIDE, *CHAPTERS], []) == []


def test_the_transcript_as_buttons_are_named():
    named = [
        "Share",
        "0 seconds welcome back",
        "4 seconds today we look",
        "58 seconds at a phone",
        "1 minute, 2 seconds it is new",
        "1 minute, 6 seconds and fast",
        "Close",
    ]
    said = va.transcript(["Transcript"], named)
    assert said[:2] == [(0, "welcome back"), (4, "today we look")] and (62, "it is new") in said


def test_the_answer_under_the_question():
    before = ["I Responded To My Biggest Haters", "Ask about this video", "Comments", "First!", "Great video", "Wow"]
    page = [*before[:2], va.TO_GEMINI, "Thinking...", *before[2:]]
    assert va.gemini_answer(page, va.TO_GEMINI, before) == ""
    page = [
        *before[:2],
        va.TO_GEMINI,
        "MrBeast",
        "answers his critics",
        ",",
        "and thanks partners.",
        "AI can make mistakes",
        *before[2:],
    ]
    assert va.gemini_answer(page, va.TO_GEMINI, before) == "MrBeast answers his critics, and thanks partners."
    page = [va.TO_GEMINI, "He answers.", *before[2:], "loaded later"]  # no line at the foot
    assert va.gemini_answer(page, va.TO_GEMINI, before) == "He answers."


def test_gemini_times_are_buttons():
    page = ["Title", "When is the unboxing?", "It starts at", "AI can make mistakes"]
    assert va.new_times(["Like", "0:12", "1:14", "Share"], ["Like", "0:12", "Share"]) == ["1:14"]
    assert va.new_times(["0:12", "0:12"], ["0:12"]) == ["0:12"]  # the same time once more, in the new answer
    assert va.new_times(["Seek to 2:05", "Up next"], []) == ["Seek to 2:05"]
    assert va.gemini_answer(page, "When is the unboxing?", []) == "It starts at"
    page = ["Title", va.TO_GEMINI, "It tests the camera (", " - ", ",", " - ", ")", ".", "AI can make mistakes"]
    assert va.gemini_answer(page, va.TO_GEMINI, []) == "It tests the camera."


class Model:
    brief, name = True, "test"

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    async def stream(self, messages, *a, **kw):
        self.asked.append(messages[-1].content)
        yield self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def test_a_long_video_is_read_in_parts_and_each_fits():
    model = Model("a note")
    said = [(i * 3, "word " * 12) for i in range(1200)]
    assert asyncio.run(va.from_transcript(model, said, va.video_ask("summarize this video"))) == "a note"
    assert len(model.asked) == len(va.parts_of([w + " " for _, w in said])) + 1 <= va.PARTS + 1
    assert all(len(p) < va.PART_CHARS + 900 for p in model.asked)


def test_nothing_is_made_up_about_a_long_video():
    said = [(i * 3, "word " * 12) for i in range(1200)]
    model = Model("none")
    assert asyncio.run(va.from_transcript(model, said, va.video_ask("What does he say about the headphones?"))) == ""
    assert "Question about the video: What does he say about the headphones?" in model.asked[0] and len(
        model.asked
    ) == len(va.parts_of([w + " " for _, w in said]))
    # A time that is in none of the lines it was shown.
    assert asyncio.run(va.from_transcript(Model("0:01"), said, va.video_ask("skip to the part where he laughs"))) == ""


def el(name, x, y, role="AXButton", **kw):
    return dict(role=role, title=name, x=x, y=y, w=60, h=30, enabled=True, **kw)


ROW = [
    el("Dislike this video", 600, 600),
    el("Share", 680, 600),
    el("More actions", 900, 600),
    el("More actions", 1200, 300),
    el("Theater mode (t)", 800, 540),
]


class Page(steps.Steps):
    """YouTube with the parts that a test gives it; the steps run as the loop would run them."""

    def __init__(self, task, model, ask=None, has_transcript=True, reads=True, video=True, time_button=False):
        self.task, self.provider, self.eyes, self.table, self.space = task, model, object(), None, NORM1000
        self.cfg = SimpleNamespace(dry_run=False, guide=False)
        self.gate = SimpleNamespace(confirmations=False)
        frame = Frame(b"", 1440, 900, 0.0)
        self.ring = SimpleNamespace(newest=lambda: frame)
        self.frame, self.ask, self.has_transcript, self.video, self.time_button = (
            frame,
            ask,
            has_transcript,
            video,
            time_button,
        )
        self.state, self._ran, self.ran = "page", [], []
        self._screens, self._clicks, self.depth, self.question = 0, [], 0, ""
        if not reads:
            self.page_text = None

    def frontmost_app(self):
        return "Orion"

    def _stopping(self):
        return False

    def _in_text_field(self):
        return False

    def _log(self, *a, **kw):
        pass

    async def _player_shows(self):
        return self.depth < 300

    async def controls(self, frame):
        if not self.video:
            return [el("Reload", 10, 10)]
        row = [*ROW, *([el("Ask", 760, 600)] if self.ask == "row" else [])] if self.depth < 500 else []
        row += [el("...more", 900, 800)] if self.state == "page" and self.depth < 500 else []
        row += (
            [el("Show transcript", 100, 500)]
            if self.state == "unfolded" and self.depth >= 1000 and self.has_transcript
            else []
        )
        return row + (
            [el("", 1000, 800, "AXTextField", placeholder="Ask a question...")] if self.state == "panel" else []
        )

    async def page_text(self):
        if self.state == "answered" and self.time_button:
            return ["Title", self.question, "AI can make mistakes"], ["Like", "0:05", "1:14", "Share"]
        if self.state == "answered":
            return ["Title", self.question, "Gemini says: at 3:10 he explains it.", "AI can make mistakes"], []
        if self.time_button:
            return ["Title"], ["Like", "0:05", "Share"]
        return (["Title", *LINES] if self.state == "lines" else ["Title"]), (
            ["Dislike this video", "Share"] if self.video else []
        )  # the whole window

    async def _controls_now(self, frame):
        return await self.controls(frame)

    async def go(self):
        for turn in range(1, 25):
            written = await self._skip_checked(self.frame) or await self._about_video(self.frame, turn)
            if not written:
                return None
            for line in written.split("\n"):
                cmd = parse_line(line)
                assert hasattr(cmd, "verb"), line
                self.ran.append(line)
                self._ran.append(cmd)
                if cmd.verb == "done":
                    return line
                self.act(cmd, line)
        raise AssertionError(self.ran)

    def act(self, cmd, line):
        assert "More actions" not in line  # its menu has only Report (the owner, 21 December)
        if cmd.verb == "scroll":
            self.depth = max(0, self.depth + cmd.args["dy"])
        elif cmd.verb == "type" and self.state == "panel":
            self.question = cmd.args["text"]
        elif line == "press return":
            self.state = "answered"
        elif line == "press escape":
            self.state = "page"
        elif cmd.verb == "click":
            for name, state in (
                ('"Ask"', "panel"),
                ("more", "unfolded"),
                ("Show transcript", "lines"),
            ):
                if name in line:
                    self.state = "page" if state == self.state == "panel" else state  # Ask again closes it
                    return


def run(*a, **kw):
    page = Page(*a, **kw)
    return asyncio.run(page.go()), page


def test_gemini_is_asked_first():
    end, page = run("Summarize this video", Model("no"), ask="row")
    assert page.question == "summarize video in a concise way" and not page.provider.asked
    # It is in Gemini's panel: not a second time in a bubble (the owner, 20 December).
    assert end == f'done "{steps.GEMINI_SUMMED}"' and not [r for r in page.ran if r.startswith("answer")]
    assert page.answer == "Gemini says: at 3:10 he explains it."


def test_an_answer_from_gemini_is_shown():
    end, page = run("What does he say about the battery?", Model("no"), ask="row")
    assert end == 'done "answered"' and page.ran[-2] == 'answer "Gemini says: at 3:10 he explains it."'


def test_without_ask_the_transcript_goes_to_the_model_here():
    end, page = run("Summarize this video", Model("It is about words."))
    # 20 December: the owner could not tell whether the whole transcript was read.
    assert (
        end == 'done "Answered from the transcript, 0:00 to 2:36, 40 lines"'
        and page.ran[-2] == 'answer "It is about words."'
    )
    assert "these are the words number 39" in page.provider.asked[-1]
    assert [r for r in page.ran if "Show transcript" in r] and not [r for r in page.ran if r.startswith("type")]


def test_a_press_that_fell_beside_the_button_is_made_again():
    class Shifts(Page):
        presses = 0

        def act(self, cmd, line):
            if "Show transcript" in line:
                self.presses += 1
                if self.presses == 1:
                    return  # an advert pushed the button away
            super().act(cmd, line)

    page = Shifts("Summarize this video", Model("It is about words."))
    assert "Answered from the transcript" in asyncio.run(page.go()) and page.presses == 2


def test_without_either_it_says_so():
    end, page = run("Summarize this video", Model("no"), has_transcript=False)
    assert end == 'done "answered"' and "no Ask button, and I could not open its description" in page.ran[-2]  # this page never says that it is open


def test_the_summary_goes_into_a_new_note():
    end, page = run(LIVE, Model("The Title"), ask="row")
    assert end == 'done "Saved in a new note"' and page.ran[-4:-2] == ['open "Notes"', "press cmd+n"]
    assert "The Title" in page.ran[-2] and "Gemini says" in page.ran[-2]


def test_to_the_part_where():
    end, page = run("Skip to the part where he explains it", Model("no"), ask="row")
    assert end == 'done "Skipped to 3:10"' and page.ran[-4:-1] == ["press tab", "press 0", "press l x19"]
    end, page = run("Skip to the part where he explains it", Model("1:04"))
    assert end == 'done "Skipped to 1:04"'


def test_to_the_time_gemini_gives_as_a_button():
    """20 December: Gemini's answer was only the button "1:14", and the transcript was opened instead."""
    end, page = run("Skip to the part of the video that shows the unboxing", Model("no"), ask="row", time_button=True)
    assert end == 'done "Skipped to 1:14"' and not [r for r in page.ran if "transcript" in r.lower()]
    assert page.ran[-5:-1] == ["press tab", "press 0", "press l x7", "press right"] and not page.provider.asked


def test_scrolled_down_it_goes_up_to_the_buttons_first():
    """20 December: scrolled down by earlier requests, it went further down and said there was no Ask button."""
    page = Page("What cameras does he use?", Model("no"), ask="row")
    page.depth = 3000
    end = asyncio.run(page.go())
    assert (
        page.ran[0] == "scroll 500 550 0 -9000"
        and end == 'done "answered"'
        and page.question.startswith("What cameras does he use?")
    )
    assert (
        va.video_ask("Can you skip to where the answer is given?").question
        == "At what time in the video is the part where the answer is given? Reply with only the timestamp."
    )


def test_a_vague_question_off_youtube_is_left_to_the_model():
    end, page = run("How much money did he pay for it?", Model("no"), video=False)
    assert end is None and not page.ran and not page.provider.asked  # no look at the picture either


def test_something_else_is_open():
    end, page = run("Summarize this", Model("no"), video=False)
    assert end is None and not page.ran


def test_an_app_that_cannot_read_the_page():
    end, page = run("What does he say about the war?", Model("He talks."), ask="row", reads=False)
    assert page.ran[-2] == 'answer "He talks."' and end
    end, page = run("What is this video about?", Model("He talks."), ask="row", reads=False)
    assert end == f'done "{steps.GEMINI_SUMMED}"'  # 28 December: what it is about stays in the panel, like a summary
    end, page = run("Summarize this video", Model("He talks."), ask="row", reads=False)
    assert end == f'done "{steps.GEMINI_SUMMED}"'


def test_in_the_real_loop(monkeypatch):
    """The loop hands over to these steps, and the model writes no line."""
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live(
        'say "not this"\n',
        early_done_threshold=None,
        verify_done=False,
        platform="macos",
        coordinate_space="norm1000",
        max_turns=8,
    )
    provider.brief, brain.eyes, brain.frontmost_app = True, object(), lambda: "Orion"
    _screen_moves_after_each_action(brain)

    async def controls(frame):
        field = dict(
            role="AXTextField",
            placeholder="Ask a question...",
            x=frame.width // 2,
            y=frame.height // 2,
            w=80,
            h=20,
            enabled=True,
        )
        return [el("Pause (k)", 10, frame.height // 2), field]

    async def page_text():
        asked = any(c.raw == "press return" for c in brain._ran)
        return (["Title", va.TO_GEMINI, "It is about haters."] if asked else ["Title"]), []

    brain.controls, brain.page_text = controls, page_text
    result = asyncio.run(brain.run("Summarize this video"))
    ran = [c.raw for c in brain._ran]
    assert result.status == "done" and brain.answer == "It is about haters." and not provider.calls
    assert [r.split()[0] for r in ran[:3]] == ["click", "type", "press"]


# ------------------------------------------------------------ the player's keys
SLOWEST = ["press shift+,"] * 7
PLAYER = [el("Pause (k)", 10, 10), el("Subtitles/closed captions (c)", 60, 10, value="1")]


@pytest.mark.parametrize(
    "said, want, keys",
    [
        ("Turn on the captions", "captions_on", []),
        ("turn the subtitles off", "captions_off", ["press c"]),
        ("Play the next video.", "next", ["press shift+n"]),
        ("start the video over", "restart", ["press 0"]),
        ("theater mode", "theater", ["press t"]),
        ("Speed up the video", "faster", ["press shift+."]),
        ("slow it down", "slower", ["press shift+,"]),
        ("play it at 1.5x", "speed 1.5", [*SLOWEST, *["press shift+."] * 5]),
        ("normal speed", "speed 1", [*SLOWEST, *["press shift+."] * 3]),
        ("Play the video at double speed", "speed 2", [*SLOWEST, *["press shift+."] * 7]),
    ],
)
def test_the_keys_of_the_player(said, want, keys):
    found = instant.match(said, platform="macos", app="Orion")
    assert found.kind == "video" and found.text == want
    assert instant.video_lines(want, PLAYER, True) == keys
    assert all(hasattr(parse_line(k), "verb") for k in keys)
    other = instant.match(said, platform="macos", app="Notes")
    assert other is None or other.kind != "video"


def test_keys_only_with_a_player():
    assert instant.video_lines("next", [el("Reload", 1, 1)], True) is None
    assert instant.match("skip the ad", platform="macos", app="Orion").text == "skip_ad"
    assert all(instant.SKIP_AD.fullmatch(n) for n in ("Skip", "Skip Ad", "Skip ads")) and not instant.SKIP_AD.fullmatch(
        "Skip navigation"
    )
    assert instant.video_speed("play it at 3x") is None


def test_an_ad_at_the_top_of_the_results_is_left(monkeypatch):
    """20 December: the first result was an ad, and its page opened instead of a video."""
    from tantis.brain import loop

    sought, shows = [], ["no", "no", "no", "yes"]

    async def find(_eyes, name, _frame):
        sought.append(name)
        return (300, 200)

    async def plays(*_):
        return shows.pop(0) if len(shows) > 1 else shows[0]

    monkeypatch.setattr(loop, "find", find)
    monkeypatch.setattr(loop, "youtube_video", plays)
    real = _live

    def with_eyes(*a, **kw):
        out = real(*a, **kw)
        out[0].eyes = object()
        return out

    monkeypatch.setattr("test_failed_runs_dec19._live", with_eyes)
    listed = [("Merge sort and C programming, build it fast", "1d ago"), ("Merge sort in C programming", "2y ago")]
    task = "Can you play me a YouTube video about merge sort and C programming?"
    result, ran, _ = hunt(monkeypatch, task, ["videos"], [listed], max_turns=6)
    assert [r.split()[0] for r in ran[:4]] == ["open", "click", "press", "click"] and ran[2] == "press cmd+["
    assert sought[0] != sought[1] and "Merge sort in C programming" in sought[1]
    assert result.status == "done"
    from tantis.brain import videos

    assert "Leave out ads" in videos.LIST_PROMPT and "Leave out ads" in videos.FITS_PROMPT


@pytest.mark.parametrize(
    "said, words",
    [
        ("Find me a video about the iPhone.", "the iPhone"),
        ("Can you find me some videos on merge sort?", "merge sort"),
        ("Look up a video on how to tie a tie", "how to tie a tie"),
        ("Find me a video of my trip", None),
        ("find the video about the iPhone that I watched yesterday", None),
        ("find me a video that I recorded about cats", None),
        ("find a video about cooking and play it", None),
    ],
)
def test_a_video_about_something_is_a_youtube_search(said, words):
    """20 December: "Find me a video about the iPhone" names no site, went to the model and ended after 10 turns."""
    from tantis.websites import site_search

    found = site_search(said)
    assert (found[1] if found else None) == words
    if words:
        assert found[0].startswith("https://www.youtube.com/results?search_query=")
        from tantis.websites import plays_one

        # One video: found and played, not only searched. Videos: their results.
        assert (instant.match(said, platform="macos", app="Orion") is None) == plays_one(said)


@pytest.mark.parametrize(
    "said, plays",
    [
        ("Can you pull up a video about the most recent iPhone?", True),
        ("Open YouTube and find me a video on the iPhone Duo.", True),
        ("Show me a video on merge sort", True),
        ("Find me a YouTube video on how to make a prime rib roast.", True),
        ("Find me some YouTube videos on how to make a prime rib roast.", False),
        ("Find me videos about the iPhone 18", False),
        ("find me a video about cats but don't play it", False),
        ("Pull up a video about cooking, don't play it yet", False),
        ("Look up MrBeast on YouTube", False),
    ],
)
def test_one_video_is_played_and_videos_are_not(said, plays):
    """The owner, 20 December: "a video" plays, "videos" do not, nor one the user says not to play."""
    from tantis.websites import plays_one

    found = instant.match(said, platform="macos", app="Orion")
    assert plays_one(said) == plays and (found is None) == plays
    if not plays:
        assert found.kind == "open" and "youtube.com/results" in found.text and "play" not in found.text


@pytest.mark.parametrize(
    "task, words, title",
    [
        (
            "Can you pull up a video about the most recent iPhone?",
            "the+most+recent+iPhone",
            "iPhone 18 Pro review: the most recent iPhone",
        ),
        # 20 December, 17:44: "a YouTube video on" was left to the model, which clicked something at the side.
        (
            "Find me a YouTube video on how to make a prime rib roast.",
            "how+to+make+a+prime+rib+roast",
            "How to make a prime rib roast",
        ),
    ],
)
def test_pull_up_a_video_plays_the_one_that_fits(monkeypatch, task, words, title):
    """20 December: "Can you pull up a video about the most recent iPhone?" only opened the results."""
    from tantis.brain import loop

    async def find(_eyes, name, _frame):
        return (300, 200)

    async def plays(*_):
        return "yes"

    monkeypatch.setattr(loop, "find", find)
    monkeypatch.setattr(loop, "youtube_video", plays)
    real = _live

    def with_eyes(*a, **kw):
        out = real(*a, **kw)
        out[0].eyes = object()
        return out

    monkeypatch.setattr("test_failed_runs_dec19._live", with_eyes)
    listed = [(title, "2d ago"), ("Cooking pasta", "1y ago")]
    result, ran, calls = hunt(monkeypatch, task, ["videos"], [listed], max_turns=4)
    assert ran[0].startswith(f'open "https://www.youtube.com/results?search_query={words}') and ran[1].startswith(
        "click"
    )
    assert (result.status, result.summary) == ("done", f"Playing: {title}") and not calls


def test_a_short_and_an_ad_are_never_played(monkeypatch):
    """20 December, 17:46: "Play a YouTube video about the new Tesla" clicked a Short, then an ad.
    The page names an ordinary video with its length; a Short and an ad have none."""
    from tantis.brain import loop

    clicked = []

    async def plays(*_):
        return "yes"

    async def find(_eyes, name, _frame):  # the eyes are not asked any more
        raise AssertionError(name)

    monkeypatch.setattr(loop, "youtube_video", plays)
    monkeypatch.setattr(loop, "find", find)
    links = [
        dict(
            role="AXLink",
            title="Tesla Model Y ad: book a test drive Sponsored",
            x=200,
            y=100,
            w=400,
            h=30,
            enabled=True,
        ),
        dict(
            role="AXLink", title="The NEW Tesla Roadster Is INSANE!! #usa", x=200, y=300, w=200, h=30, enabled=True
        ),  # a Short
        dict(
            role="AXLink",
            title="32 seconds ... the cutoff Tesla is going to give you",
            x=600,
            y=450,
            w=400,
            h=30,
            enabled=True,
        ),
        dict(
            role="AXLink",
            title="Tesla's NEW 2027 Model Y Has a HUGE Surprise! 21 minutes",
            x=600,
            y=500,
            w=400,
            h=30,
            enabled=True,
        ),
    ]
    real = _live

    def with_page(*a, **kw):
        out = real(*a, **kw)
        out[0].eyes = object()

        async def controls(frame):
            return links

        out[0].controls = controls
        return out

    monkeypatch.setattr("test_failed_runs_dec19._live", with_page)
    result, ran, calls = hunt(
        monkeypatch,
        "Play a YouTube video about the new Tesla.",
        ["videos"],
        [[("Tesla Model Y ad", "1d ago")]],
        max_turns=4,
    )
    clicked = [r for r in ran if r.startswith("click")]
    assert len(clicked) == 1 and result.summary == "Playing: Tesla's NEW 2027 Model Y Has a HUGE Surprise!"
    assert (
        loop.WATCH_LINK.match("Tesla Has a BIG Surprise For 2027! 1 hour, 2 minutes")["title"]
        == "Tesla Has a BIG Surprise For 2027!"
    )
    assert not loop.WATCH_LINK.match("The NEW Tesla Roadster Is INSANE!! #usa")


class PanelPage(Page):
    """Gemini's answer is a button for the time, in the panel above its field."""

    async def controls(self, frame):
        if self.state == "answered":
            field = el("", 1300, 800, "AXTextField", placeholder="Ask a question...")
            bar = {**el("", 100, 700, "AXSlider"), "value": "754 of 1800"}  # where the click on that time took it
            return [*ROW, el("0:05", 1250, 300), el("12:34", 1250, 650), field, bar]
        return await super().controls(frame)

    async def page_text(self):
        if self.state == "answered":
            return ["Title", self.question, "He talks about the price at", "AI can make mistakes"], ["Like", "Share"]
        return ["Title"], ["Like", "Share"]


def test_gemini_time_is_clicked(monkeypatch):
    """20 December, 17:49: Gemini found where MKBHD talks about the price, and the time was not clicked."""

    async def reads(_provider, _frame, _question):
        return "12:34"

    monkeypatch.setattr(va, "read_answer", reads)
    page = PanelPage(
        "Can you skip to the part of the video where MKBHD talks about the price of the car?", Model("no"), ask="row"
    )
    end = asyncio.run(page.go())
    assert end == 'done "Skipped to 12:34"' and page.ran[-3].startswith("click ") and '"12:34"' in page.ran[-3]
    assert page.ran[-2].startswith("move ")  # 26 December: the player's bar is looked at before that is said
    assert not [r for r in page.ran if "transcript" in r.lower() or r.startswith("press 0")]


def test_a_time_only_in_the_picture_is_found_there(monkeypatch):
    async def reads(_provider, _frame, _question):
        return "The price comes up at 7:40."

    monkeypatch.setattr(va, "read_answer", reads)
    page = Page("Skip to the part where he talks about the price", Model("no"), ask="row")

    async def no_time():
        if page.state == "answered":
            return ["Title", page.question, "He talks about it", "AI can make mistakes"], []
        return ["Title"], ["Dislike this video", "Share"]

    page.page_text = no_time
    end = asyncio.run(page.go())
    assert end == 'done "Skipped to 7:40"' and not [r for r in page.ran if "transcript" in r.lower()]


# 21 December, 21:43: theater mode ------------------------------------------
class Theater(Page):
    """The video fills the screen: Ask is at its bottom, the panel opens below it."""

    def __init__(self, *a, ask_at=960, open_already=False, **kw):
        super().__init__(*a, ask="row", **kw)
        self.ask_at, self.open, self.clicks = ask_at, open_already, 0

    async def controls(self, frame):
        def at(y):
            return round((y - self.depth) * 0.9)

        shown = [
            el("Theater mode (t)", 800, at(900)),
            el("Dislike this video", 600, at(self.ask_at)),
            el("Share", 680, at(self.ask_at)),
            el("Ask", 760, at(self.ask_at)),
        ]
        if self.open:
            shown.append(el("", 1000, at(self.ask_at + 540), "AXTextField", placeholder="Ask a question..."))
        return [c for c in shown if 0 <= c["y"] < 890]

    async def page_text(self):
        texts = [
            "Title",
            "5 hours ago",
            "So much for taking the week off",
            *(["Ask about this video", "AI can make mistakes, so double-check it."] if self.open else []),
        ]
        if self.state == "answered":
            texts = [
                "Title",
                self.question,
                "Gemini says: at 3:10 he explains it.",
                "AI can make mistakes, so double-check it.",
            ]
        return texts, ["Dislike this video", "Share", "Ask"]

    def act(self, cmd, line):
        if cmd.verb == "click" and '"Ask"' in line:
            self.open, self.clicks = not self.open, self.clicks + 1
        elif cmd.verb == "click" and "Ask a question" in line:
            self.state = "panel"
        else:
            super().act(cmd, line)


def theater(task, **kw):
    page = Theater(task, Model("no"), **kw)
    return asyncio.run(page.go()), page


def test_in_theater_mode_it_scrolls_to_the_panel(monkeypatch):
    end, page = theater("Give me a summary of this video.")
    assert end == f'done "{steps.GEMINI_SUMMED}"' and page.question and not page.provider.asked and page.clicks == 1
    scrolls = [r for r in page.ran if r.startswith("scroll")]
    assert len(scrolls) == 1 and page.depth > 0  # it stays at the summary


def test_an_open_panel_out_of_sight_is_not_left_closed():
    """The second question of 21:44 pressed Ask again, and that closed it. Now a second press opens it anew."""
    end, page = theater("Skip to where he compares this new model of AI to the old ones.", open_already=True)
    assert (
        end == 'done "Skipped to 3:10"' and page.clicks == 2 and page.open and page.question.startswith("At what time")
    )
    assert page.depth == 0 and page.ran[-2].startswith("scroll")  # back up at the video


def test_an_answer_goes_back_up_to_the_video():
    end, page = theater("What does he say about the price?")
    assert end == 'done "answered"' and "Gemini says" in page.ran[-2] and page.depth == 0


def test_buttons_below_the_screen():
    end, page = theater("Give me a summary of this video.", ask_at=1250)
    assert end == f'done "{steps.GEMINI_SUMMED}"' and page.clicks == 1 and "transcript" not in " ".join(page.ran)


def test_comments_are_no_transcript():
    comments = [
        "So much for taking the week off...",
        "5 hours ago",
        "Claude Opus 5.6 is out",
        "5 hours ago (edited)",
        "I used it all day",
        "4 hours ago",
        "Great video",
        "5 hours ago",
        "Thanks a lot",
        "5 hours ago",
        "First",
    ]
    assert va.transcript(comments, comments) == []
    assert len(va.transcript(["Transcript", *LINES, *comments], [])) == 40
    spoken = [
        "0 seconds two hours ago I got this phone and it is really the best one",
        "4 seconds today we look",
        "8 seconds at a phone",
        "12 seconds it is new",
    ]
    assert len(va.transcript(spoken)) == 4


def test_the_part_where_is_reached_at_double_speed(monkeypatch):
    """23 December, 03:55: "Skipped to 4:05" was at 8:11, for the keys go twice as far at double speed."""

    class Bar(PanelPage):
        at = 60

        async def controls(self, frame):
            bar = dict(role="AXSlider", title="Seek slider", x=30, y=720, w=900, h=8, value=f"{self.at} of 1800")
            return [bar] + [c for c in await super().controls(frame) if c.get("title") != "12:34"]

        def act(self, cmd, line):
            self.at = 0 if line == "press 0" else self.at + 2 * pressed([line])
            if cmd.verb != "press" or line == "press return":
                super().act(cmd, line)

    async def reads(_provider, _frame, _question):
        return "12:34"

    monkeypatch.setattr(va, "read_answer", reads)
    page = Bar("skip to the part of the video where he talks about the price", Model("no"), ask="row")
    assert asyncio.run(page.go()) == 'done "Skipped to 12:34"' and abs(page.at - 754) <= 5, page.ran
