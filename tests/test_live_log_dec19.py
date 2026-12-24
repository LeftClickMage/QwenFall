"""The Live test of 19 December, 23:24 to 23:40: twelve things that went wrong, one part of this file each."""

import asyncio
import json
import math
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from qwenfall import instant, leading
from qwenfall.audio.utterance import clean_transcript
from qwenfall.brain import cards, clean, exam, loop, steps, videos
from qwenfall.brain.answers import asks_for_new, points_back, stand_alone, wants_answer
from qwenfall.brain.prompt import page_is_here, scrolls_to_find, words_on_page
from qwenfall.commands import parse_line
from qwenfall.live import local
from qwenfall.server.dispatch import WireSink
from qwenfall.types import Frame
from qwenfall.live.local import LocalLive, unfinished
from test_autopilot import planner
from test_live_local import STT, Session
from test_server import ack, client, send


class Model:
    """Says these, one after the other."""

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    async def stream(self, messages, *a, **kw):
        self.asked.append(messages[-1].content)
        yield self.replies.pop(0) if self.replies else ""


def match(said, app="Orion", **kw):
    return instant.match(clean_transcript(said), platform="macos", app=app, **kw)


# ------------------------------------------------------------- 1 the real page
@pytest.mark.parametrize(
    "task, opens",
    [
        ("Find out how many awards Jordan REED has on IMDb", True),
        ("Look up the hardest classes at Stanford", True),
        ("Can you find me how many awards Jordan REED has on IMDb and put that into a new note?", True),
        ("Look up the weather in New York", False),  # Google's own box is newer than any page
        ("Look up what time it is in Tokyo", False),
        ("What is on my screen?", False),
    ],
)
def test_which_lookups_open_the_page(task, opens):
    assert steps.opens_pages(task) is opens


@pytest.mark.parametrize(
    "task, searches",
    [
        ("Find out how many awards Jordan REED has on IMDb", True),
        ("Look up the best places in New Jersey and put a summary in a new note", True),
        ("Read this page and put a summary in a new note", False),
        ("Look up the answer to the question on my screen", False),
    ],
)
def test_the_search_itself_needs_no_model(task, searches):
    assert steps.starts_with_search(task) is searches


def test_a_question_is_no_search_on_the_site():
    assert match("Find out how many awards Jordan REED has on IMDb") is None
    assert "q=Jordan+REED" in match("Find Jordan REED on IMDb").text


# -------------------------------------------------------------- 2, 4, 7, 8 at once
def test_a_scroll_is_most_of_a_page():
    assert instant.plan(match("Scroll down."), 1568, 1018) == ["scroll 784 509 0 692"]
    assert match("scroll down a little").dy == 120


@pytest.mark.parametrize(
    "said", ["Close this tab.", "Can you close this tab?", "close the tab", "Uh close that tab please."]
)
def test_closing_a_tab_is_one_key(said):
    assert match(said).keys == ("cmd", "w")
    assert match(said, app="Notes") is None  # there it would close the note


def test_which_tab_is_for_the_model():
    assert match("close the YouTube tab") is None and match("close the second tab") is None
    assert match("reopen the last tab").keys == ("cmd", "shift", "t")


@pytest.mark.parametrize(
    "said, do",
    [
        ("Pause the video.", "pause"),
        ("Can you pause it?", "pause"),
        ("resume", "resume"),
        ("stop the video", "pause"),
        ("unmute", "unmute"),
    ],
)
def test_the_player_has_keys(said, do):
    assert (match(said).kind, match(said).text) == ("video", do)


def test_playing_something_is_no_key():
    assert (
        match("Play the video") is None
        and match("pause at two minutes") is None
        and match("pause", app="Notes") is None
    )


def button(title, x=100, y=100, w=40, h=40, role="AXButton", **kw):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, enabled=True, **kw)


def test_the_key_fits_what_the_video_does_now():
    youtube, netflix = [button("Pause keyboard shortcut k")], [button("Pause")]
    assert instant.video_lines("pause", youtube, True) == ["press k"]
    assert instant.video_lines("resume", youtube, True) == []  # it plays already
    assert instant.video_lines("pause", [button("Play (k)")], True) == []
    assert instant.video_lines("pause", netflix, True) == ["move 120 108", "wait 150", 'click 120 120 "Pause"']  # 23 December: Space went to the page
    assert instant.video_lines("resume", [button("Play", w=30), button("Play", x=300, w=60)], True) [-1:] == ['click 330 120 "Resume"']
    assert instant.video_lines("pause", None, True, in_text=True) == ["press tab", "press k"]
    assert instant.video_lines("pause", None, False) == ["press space"]


def test_first_in_a_title_is_no_first_result():
    assert match("Please look up Super 4 First Contact on YouTube.").text.endswith("search_query=Super+4+First+Contact")
    assert match("look up the first video on YouTube") is None


@pytest.mark.parametrize("said", ["Uh pull up IMDb.", "Go back to IMDB.", "And then go to IMDb"])
def test_a_site_by_name_opens_at_once(said):
    assert match(said).text == "https://www.imdb.com"


def test_words_said_twice():
    assert clean_transcript("Pull up the pull up the correct video.") == "Pull up the correct video."
    assert clean_transcript("And and open it.") == "And open it."
    assert clean_transcript('type "ha ha the the"') == 'type "ha ha the the"'
    assert clean_transcript("bye bye bye bye") == "bye bye bye bye"


def test_a_course_number_as_it_is_said():
    assert clean_transcript("find ECE2K2.") == "find ECE 20002." and clean_transcript("it costs 2K") == "it costs 2K"


# ------------------------------------------------------------------- 3 memory
@pytest.mark.parametrize(
    "said", ["Go back to IMDB.", "find his most recent short film", "Uh pull up IMDb.", "Who directed it?"]
)
def test_a_new_thing_to_do_is_no_change_to_the_last_answer(said):
    assert asks_for_new(said)


@pytest.mark.parametrize("said", ["make it shorter", "you forgot the space", "explain it simpler"])
def test_a_change_to_the_answer_still_is_one(said):
    assert not asks_for_new(said)


def test_his_films_are_of_somebody():
    assert points_back("find his most recent short film") and not points_back("find Nolan and play his latest film")
    earlier = [("Look up Jordan Reed on IMDb", "5 wins")]
    full = "Find Jordan Reed's most recent short film"
    assert asyncio.run(stand_alone(Model(full), earlier, "Find his most recent short film")) == full
    # A name from nowhere, or an answer instead of the sentence: the words stay.
    for wrong in ("Find Steven Spielberg's most recent short film", "It is called Jordan Reed", ""):
        assert (
            asyncio.run(stand_alone(Model(wrong), earlier, "Find his most recent short film"))
            == "Find his most recent short film"
        )


# ------------------------------------------------------------------ 5 comments
@pytest.mark.parametrize(
    "task, deletes",
    [
        ("Can you delete my comment?", True),
        ("The comment is still there, can you delete it?", True),
        ("Can you delete the comment that says this video is hilarious?", True),
        ("Write me a comment.", False),
        ("Can you delete the highlighted file?", False),
        ("delete the last email", False),
    ],
)
def test_what_deletes_a_comment(task, deletes):
    assert steps.deletes_comment(task) is deletes


# ----------------------------------------------------------- 6 and 9 listening
@pytest.mark.parametrize("said", ["Can you open", "Find out what Jordan REED's", "Look up the", "and then.", "Pull up"])
def test_half_a_sentence(said):
    assert unfinished(said)


@pytest.mark.parametrize(
    "said",
    [
        "Open Google.",
        "What is it?",
        "And open it.",
        "Pause",
        "Scroll down.",
        "who is that",
        "Look it up",
        "what's that",
    ],
)
def test_a_whole_one(said):
    assert not unfinished(said)


@pytest.fixture
def meant(monkeypatch):
    async def for_qwenfall(_provider, text):
        return "talk" not in text

    monkeypatch.setattr(local, "for_qwenfall", for_qwenfall)
    monkeypatch.setattr(local, "heard_speech", lambda _pcm, _rate: True)
    monkeypatch.setattr("qwenfall.providers.get_provider", lambda *_: None)
    monkeypatch.setattr(local, "JOIN_S", 0.15)


def live(*texts, setup=None, between=None, after=0.05):
    async def go():
        s = Session()
        agent = LocalLive(s, stt=STT(*texts))
        if setup:
            setup(s)
        await agent.start()
        for i in range(len(texts)):
            agent.heard.put_nowait(b"pcm")
            await asyncio.sleep(0.03)
            if between:
                between(s, agent, i)
        await asyncio.sleep(after)
        await agent.close()
        return s

    return asyncio.run(go())


def test_a_pause_does_not_cut_a_sentence(meant):
    assert live("Can you open", "the tab with my mail").started == [("Can you open the tab with my mail", True)]


def test_the_halves_join_without_the_question_mark(meant):
    """Speech-to-text ends "Can you open" with a question mark."""
    assert live("Can you open?", "YouTube and lookup cat videos").started == [
        ("Can you open YouTube and look up cat videos", True)
    ]


def test_half_a_sentence_alone_starts_nothing(meant):
    assert live("Look up the", after=0.5).started == []


def busy(s, agent, i):
    s.busy = s.current is not None


def test_a_new_request_ends_the_task_before_it(meant):
    s = live("please find the cheapest flight", "look up Jordan Reed on IMDb", between=busy)
    assert [t for t, _ in s.started] == [
        "please find the cheapest flight",
        "look up Jordan Reed on IMDb",
    ] and s.stops >= 1


def test_talk_does_not_end_it(meant):
    s = live("please find the cheapest flight", "we talk about the dinner", between=busy)
    assert len(s.started) == 1


def test_what_is_added_waits_for_it(meant):
    def step(s, agent, i):
        s.busy, s.steps = i == 0, ("click",)

    async def go():
        s = Session()
        agent = LocalLive(s, stt=STT("please find the cheapest flight", "and then open my notes about it"))
        await agent.start()
        agent.heard.put_nowait(b"pcm")
        await asyncio.sleep(0.03)
        s.busy, s.steps = True, ("click",)
        agent.heard.put_nowait(b"pcm")
        await asyncio.sleep(0.05)
        assert len(s.started) == 1 and agent.waiting and not s.stops
        s.busy = False
        await asyncio.sleep(0.4)
        await agent.close()
        return s

    assert asyncio.run(go()).started[1][0] == "and then open my notes about it"


def test_words_added_before_anything_ran_join_the_request(meant):
    s = live("look up Super Four First Contact please", "on YouTube", between=busy)
    assert s.started[-1][0] == "look up Super Four First Contact please on YouTube"


def test_the_first_step_runs_while_the_rest_is_said(meant):
    async def go():
        s = Session()
        s.began = "open google"
        agent = LocalLive(s, stt=STT("Open Google, then look up the tallest building."))
        await agent.start()
        await agent._so_far("Open Google then look")
        assert s.led and agent.task_id == 50
        agent.heard.put_nowait(b"pcm")
        await asyncio.sleep(0.05)
        await agent.close()
        return s

    s = asyncio.run(go())
    assert s.started == [("Look up the tallest building.", True)]


@pytest.mark.parametrize(
    "said, opens",
    [
        ("Open Google, then look up", "https://www.google.com"),
        ("Uh can you open YouTube and then find", "https://www.youtube.com"),
        ("open notes and create", "notes"),
        ("Open Google", None),  # "... Docs" may follow
        ("open google docs and", None),
        ("delete it, then open google", None),
        ("write to mom and open google", None),
        ("quit Safari, then open Notes", None),  # only what changes nothing
    ],
)
def test_what_may_run_before_the_sentence_is_over(said, opens):
    found = leading.first_step(said)
    assert (found[1] if found else None) == opens


def test_the_words_after_the_first_step():
    assert leading.without_step("Open Google, then look up the weather.", "open google") == "Look up the weather."
    assert leading.without_step("Open Google.", "open google") == ""
    assert leading.without_step("Open Goggle, then look", "open google") is None  # heard differently: all of it runs


@pytest.mark.parametrize(
    "said, step, opened, left",
    [
        (
            "Open Google, then look up the tallest building",
            "open google",
            "https://www.google.com",
            "Look up the tallest building",
        ),
        # Alone, these would search Google, and answer in words.
        (
            "Open YouTube and look up cat videos",
            "open youtube",
            "https://www.youtube.com",
            "Open YouTube and look up cat videos",
        ),
        ("open notes and write a list of fruit", "open notes", "notes", "open notes and write a list of fruit"),
        ("Open YouTube, then scroll down", "open youtube", "https://www.youtube.com", "Scroll down"),
        ("Open Google.", "open google", "https://www.google.com", ""),
    ],
)
def test_the_rest_runs_alone_only_when_it_means_the_same(said, step, opened, left):
    assert leading.what_is_left(said, step, opened, "Orion") == left


@pytest.mark.parametrize(
    "seen, title, maker, right",
    [
        ("The Night Shift | In This Town", "Night Shift", "Jordan Reed", False),
        ("Night Shift - short film by Jordan Reed", "Night Shift", "Jordan Reed", True),
        ("Night Shift (Official Short Film) 4K", "Night Shift", "Jordan Reed", True),
        ("Sintel - Open Movie by Blender Foundation", "Sintel", "Blender", True),
        ("Sintel", "Sintel", "", True),
        ("Big Buck Bunny", "Sintel", "", False),
        ("Elephants Dreem", "Elephants Dream", "Blender", True),
    ],
)
def test_a_video_that_only_shares_words_is_not_the_one(seen, title, maker, right):
    assert steps.right_video(seen, title, maker) is right


def test_a_white_article_is_not_the_white_results_before_it():
    def page(*lines, ring=False):
        im = Image.new("L", (1280, 800), 255)
        d = ImageDraw.Draw(im)
        for y, w in lines:
            d.rectangle([200, y, 200 + w, y + 8], fill=170)
        if ring:
            d.rectangle([190, 290, 620, 330], outline=60, width=3)
        out = BytesIO()
        im.save(out, "JPEG", quality=85)
        return Frame(out.getvalue(), 1280, 800, 0.0)

    results, article = [(200, 500), (300, 400), (330, 300)], [(150, 700), (240, 600), (420, 650), (450, 500)]
    assert videos.same_picture(page(*results), page(*article))  # the older, coarse look
    assert not videos.same_page(page(*results), page(*article))
    assert videos.same_page(page(*results), page(*results, ring=True))


def test_an_open_movie_is_looked_up():
    """ "open" was read as an order, and the model typed a film it remembered."""
    task = "Find out which Blender open movie came out in 2010 and then pull it up on YouTube."
    assert steps.starts_with_search(task)
    assert not wants_answer("Open movies on my desktop")


@pytest.mark.parametrize(
    "task, name, there",
    [
        ("Go to the exams for MA 11010.", "Study by Exam", True),
        ("Can you open the resources for ECE 20002?", "Resources", True),
        ("Go to the exams for MA 11010 and solve the first problem", "Study by Exam", False),
        ("Go to the exams for MA 11010, then open exam 2", "Study by Exam", False),
        ("Start the exam for MA 11010", "Study by Exam", False),
        ("Open MA 11010", "Study by Topic", False),
    ],
)
def test_one_step_to_a_place_ends_there(task, name, there):
    assert steps.goes_there(task, name) is there


@pytest.mark.parametrize(
    "task, opened, shows, done",
    [
        ("Find me a YouTube video about cats and play it.", True, "yes", "Homer for beginners"),
        ("Find me a YouTube video about cats and play it.", True, "no", ""),  # a channel, say
        ("Find me a YouTube video about cats and play it.", False, "yes", ""),  # the click did nothing
        ("play a video about cats and like it", True, "yes", ""),  # there is more to do
    ],
)
def test_a_video_that_plays_is_not_clicked_again(monkeypatch, task, opened, shows, done):
    def page(shade):
        out = BytesIO()
        im = Image.new("L", (640, 400), 255)
        ImageDraw.Draw(im).rectangle([40, 120, 400, 330], fill=shade)
        im.save(out, "JPEG")
        return Frame(out.getvalue(), 640, 400, 0.0)

    async def answers(*a):
        return shows

    async def title(*a):
        return "Homer for beginners"

    async def new_frame(before, seconds):
        return page(20) if opened else before

    monkeypatch.setattr(loop, "youtube_video", answers)
    monkeypatch.setattr(loop, "open_title", title)
    click = parse_line("click 10 10")
    b = SimpleNamespace(
        _clicks=[SimpleNamespace(before=[page(200)])], _ran=[click], _leads=lambda: True, _new_frame=new_frame, _stopping=lambda: False, _on_view=lambda _f: None, _same_page=videos.same_page,
        _log=lambda *a, **k: None, task=task, cfg=SimpleNamespace(language="en"), provider=SimpleNamespace(think_off=True),
    )  # fmt: skip
    assert asyncio.run(loop.Brain._plays_now(b)) == done


@pytest.mark.parametrize("x, waited, goes", [(563, 0.5, True), (563, 9.0, False), (700, 0.5, False)])
def test_what_the_pointer_set_going_does_not_stop_the_click(x, waited, goes):
    """A thumbnail plays as soon as the pointer is on it: the click was refused as stale."""

    def page(shade):
        out = BytesIO()
        Image.new("L", (1280, 800), shade).save(out, "JPEG")
        return out.getvalue()

    async def go():
        async with client("drive", drive_consent=True) as (ws, s):
            sent = []

            async def request(key, kind, timeout, cmds):
                sent.append(cmds[0])
                return {"ok": True}

            now = s.clock.now()
            s.request, s.cmd_id = request, "c_000000000001"
            s.clock.now = lambda: now + 20
            looked = Frame(page(40), 1280, 800, now + 10, seq=1)
            s.ring.push(looked)
            s.ring.push(Frame(page(200), 1280, 800, now + 19.9, seq=2))
            s.hovered = 563, 327, now + 20 - waited
            res = await WireSink(s).execute(parse_line(f"click {x} 327"), looked)
            return res.error, sent

    error, sent = asyncio.run(go())
    assert (error is None and sent[0]["checked"]) if goes else (error == "stale_target" and not sent)


def test_the_click_after_a_look_with_the_pointer_has_its_own_number(monkeypatch):
    """20 December, 01:51: the pointer went to the video, and the click never
    came. Both were sent under one number, and the app runs each number once."""
    planner(monkeypatch, 'click 563 327 "Summary of the Odyssey"\ndone "ok"\n')

    async def go():
        async with client("drive", drive_consent=True, capabilities=["ax.query"]) as (ws, s):
            s.confirmations, s.cfg.provider, ran, ids = False, "openrouter:test/planner", [], set()
            await send(ws, "client.state", frontmost_app="Orion")
            s.ring.push(Frame(b"\xff\xd8jpeg", 1280, 800, s.clock.now()))
            await send(ws, "input.text.append", text="play the summary")
            async with asyncio.timeout(8):
                while len(ran) < 2:
                    e = json.loads(await ws.recv())
                    if e["type"] == "ax.query":
                        other = {"role": "AXButton", "title": "Home", "x": 10, "y": 10, "w": 60, "h": 20}
                        await send(
                            ws,
                            "ax.result",
                            frame=[1280, 800],
                            windows=[],
                            query_id=e["data"]["query_id"],
                            elements=[other],
                        )
                    elif e["type"] == "computer.commands":
                        (c,) = e["data"]["cmds"]
                        if c["cmd_id"] not in ids:  # like the app: a number it knows is dropped without a word
                            ids.add(c["cmd_id"])
                            ran.append(c["line"])
                            await ack(ws, c)
            return ran

    assert [line.split()[0] for line in asyncio.run(go())] == ["move", "click"]


# -------------------------------------------------------------------- 10 cards
def card():
    """A course on boilerexams.com: four links, and an unnamed pin over the middle."""
    return [
        button("Study by Topic", 33, 569, 181, 145, "AXLink"), button("Study by Exam", 215, 569, 181, 145, "AXLink"),
        button("", 194, 694, 41, 41), button("Start Timed Exam", 33, 715, 181, 145), button("Resources", 215, 715, 181, 145, "AXLink"),
    ]  # fmt: skip


def test_a_click_on_the_pin_goes_to_the_link():
    said = "go to the exams for ECE 20002"
    assert cards.extra(card()[2], said)
    choices = cards.beside(214, 714, card(), said, 1568, 1018)
    assert len(choices) == 4 and "" not in [cards.name_of(c) for c in choices]
    best = cards.best_named(choices, said)
    assert [cards.name_of(c) for c in best] == ["Study by Exam"]  # to see them, not to start one
    assert cards.name_of(asyncio.run(cards.choose(None, choices, "ECE 20002", said))) == "Study by Exam"
    assert cards.name_of(cards.best_named(choices, "start a timed exam")[0]) == "Start Timed Exam"
    # No words fit: the model says which.
    assert cards.name_of(asyncio.run(cards.choose(Model("2"), choices, "MA 11010", "open MA 11010"))) == cards.name_of(
        choices[1]
    )


def test_the_seam_of_a_card_whose_pin_is_not_listed():
    links = [el for el in card() if el["title"]]
    assert cards.between(214, 714, links, "open it") and not cards.between(120, 640, links, "open it")
    row = [button("The whole row", 0, 0, 600, 60, "AXLink"), button("Title", 10, 10, 200, 20, "AXLink")]
    assert not cards.between(12, 12, row, "open it")


@pytest.mark.parametrize(
    "el, said, is_extra",
    [
        (button("Add to favorites"), "open the red shoes", True),
        (button("Add to favorites"), "add the red shoes to my favorites", False),
        (button("Pin"), "pin this course", False),
        (button("Pin"), "open this course", True),
        (button("Action menu"), "play the second video", True),
        (button("Share your story with us today", w=600), "read it", False),
        (button("Save", w=80), "save the file", False),
        (button("Like"), "like the video", False),
        (button("OK"), "confirm", False),
        (button("", w=300, h=200), "open it", False),
        (button("", role="AXCheckBox"), "tick it", False),
    ],
)
def test_what_is_an_extra(el, said, is_extra):
    assert cards.extra(el, said) is is_extra


def test_looking_on_this_page_goes_through_it():
    task = "On this courses page, I want you to find ECE 20002."
    assert scrolls_to_find(task) and page_is_here(task)
    assert not scrolls_to_find("find out who wrote this page") and not scrolls_to_find("find the director on that page")


# --------------------------------------------------------------------- 11 exam
@pytest.mark.parametrize(
    "task, asked",
    [
        ("I want you to go through this exam right here and then solve every single problem, press submit, go to the next problem, and then continue until you're done.", (math.inf, True)),
        ("Solve this problem and then go on to the next one and solve it", (2, False)),
        ("Solve the next two questions and submit them", (2, True)),
        ("Solve this problem and press submit, then go to the next three problems and solve and submit them too", (4, True)),
        ("do all the problems without submitting", (math.inf, False)),
        ("Solve this problem and submit it", (1, True)),
        ("Solve the problem on my screen", None),
        ("Solve question 3", None),
        ("find every video about exams", None),
    ],
)  # fmt: skip
def test_what_is_a_run_through_questions(task, asked):
    assert exam.exam_request(task) == asked


def test_only_one_question_is_sent_in():
    for name in ("Submit", "Check answer", "Submit question"):
        assert exam.SUBMITS.fullmatch(name) and not exam.ENDS_ALL.search(name)
    for name in ("Submit all and finish", "Submit quiz", "Finish attempt"):
        assert not exam.SUBMITS.fullmatch(name) and exam.ENDS_ALL.search(name)


def test_reading_the_solvers_choice():
    said = "The lines meet...\nWHY: The direction is (2, 1).\nCHOICE: **E**\nTEXT: E) (-1, 4, 0)"
    assert exam.read_choice(said) == ("E", "(-1, 4, 0)", "The direction is (2, 1).")
    assert exam.read_choice("MORE") == ("MORE", "", "") and exam.read_choice("no idea") is None


def page(n):
    from io import BytesIO

    from PIL import Image, ImageDraw

    im = Image.new("RGB", (640, 400), "white")
    ImageDraw.Draw(im).rectangle(
        [10 + 37 * n % 500, 40, 200 + 37 * n % 500, 360], fill=(n * 40 % 255, n * 90 % 255, 60)
    )
    b = BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()


class Site:
    """Questions whose Next takes the place of Submit, like boilerexams.com."""

    def __init__(self, last=4, skips=(), home=(), dialog=False):
        self.q, self.sent, self.mark, self.last = 1, False, "", last
        self.skips, self.home, self.dialog, self.log, self.away = set(skips), set(home), dialog, [], False

    def look(self):
        return self.q * 8 + 2 * self.sent + bool(self.mark) + 4 * self.away

    def do(self, line):
        if line.startswith("click") and "choice" in line:
            self.mark = line.split("choice ")[1][0]
        elif line.startswith("click"):
            if not self.sent:
                self.sent = True
                self.log.append((self.q, self.mark))
            else:
                n = self.q
                self.q, self.sent, self.mark = self.q + (2 if n in self.skips else 1), False, ""
                if n in self.home:
                    self.away = True
                self.skips.discard(n), self.home.discard(n)
        elif line.startswith("press cmd+["):
            if self.away:
                self.away = False
            else:
                self.q -= 1


def run_exam(monkeypatch, site, task="solve every problem, press submit and go to the next problem until you're done"):
    from test_server import as_brain_host
    from test_brain import _live, _screen_moves_after_each_action
    from qwenfall.types import Frame

    as_brain_host(monkeypatch, "macos")

    async def number(*_):
        return None if site.away else site.q

    async def went(*_):
        return "dialog" if site.dialog else "right" if site.sent else "open"

    async def mark(*_):
        return site.mark

    async def solve(*_):
        return "ABCDE"[site.q % 5], f"choice of {site.q}", "Because."

    async def at(_eyes, name, frame):
        return 300, 200

    async def button(_p, _f, what):
        if "next" in what:
            return "Next" if site.sent and site.q < site.last else ""
        return "" if site.sent else "Submit"

    async def there(*_):
        return True

    async def asks(*_):
        return "May we include your user ID", "Include, Don't include"

    for name, fake in dict(
        question_number=number,
        after_submit=went,
        picked=mark,
        solve_choice=solve,
        button=button,
        button_there=there,
        what_it_asks=asks,
    ).items():
        monkeypatch.setattr(exam, name, fake)
    monkeypatch.setattr(steps, "find", at)
    brain, provider, _, _ = _live(
        'done "x"\n',
        early_done_threshold=None,
        verify_done=False,
        platform="macos",
        coordinate_space="norm1000",
        draw=True,
        max_seconds=60,
    )
    provider.brief, brain.eyes = True, object()
    brain.frontmost_app = lambda: "Orion"
    execute, n = brain.executor.execute, [100]

    def push():
        n[0] += 1
        brain.ring.push(
            Frame(page(site.look()), 640, 400, brain.clock.now(), changed=True), seq=n[0]
        ) if brain.ring.newest() else None

    async def does(cmd, frame):
        res = await execute(cmd, frame)
        site.do(cmd.as_written)
        push()
        return res

    _ = _screen_moves_after_each_action
    brain.executor.execute = does

    async def new_frame(before, seconds, same=None):
        return brain.ring.newest()

    brain._new_frame = new_frame
    return brain, provider, task


def test_every_question_once_and_none_left_out(monkeypatch):
    site = Site()
    brain, provider, task = run_exam(monkeypatch, site)
    result = asyncio.run(brain.run(task))
    assert [q for q, _ in site.log] == [1, 2, 3, 4] and site.log[0] == (1, "B")
    assert result.status == "done" and result.summary == "Solved 4 questions" and not provider.calls
    assert "Question 2: C, choice of 2. Correct." in brain.answer


def test_a_question_that_was_jumped_over_is_gone_back_to(monkeypatch):
    site = Site(skips=[1])
    brain, _, task = run_exam(monkeypatch, site)
    asyncio.run(brain.run(task))
    assert [q for q, _ in site.log] == [1, 2, 3, 4]


def test_the_front_page_is_left_again(monkeypatch):
    site = Site(home=[2])
    brain, _, task = run_exam(monkeypatch, site)
    asyncio.run(brain.run(task))
    assert [q for q, _ in site.log] == [1, 2, 3, 4]


def test_this_one_and_the_next_are_two(monkeypatch):
    site = Site()
    brain, _, _ = run_exam(monkeypatch, site)
    asyncio.run(brain.run("Solve this problem and submit it, and then solve the next one"))
    assert [q for q, _ in site.log] == [1, 2]


def test_a_question_about_the_users_data_is_the_users(monkeypatch):
    site = Site(dialog=True)
    brain, _, task = run_exam(monkeypatch, site)
    result = asyncio.run(brain.run(task))
    assert result.status == "asked" and "user ID" in result.summary and "yours to choose" in result.summary
    assert len(site.log) == 1 and brain.exam_left.stage == "asked"
    # It goes on where it was.
    site.dialog, again = False, run_exam(monkeypatch, site)[0]
    again.exam_left = brain.exam_left
    asyncio.run(again.run("go on"))
    assert [q for q, _ in site.log] == [1, 2, 3, 4]


# ------------------------------------------------------------- 12 clean answers
@pytest.mark.parametrize(
    "text, shown",
    [
        ('He has 5 wins.", done "answered', "He has 5 wins."),
        ('He has 5 wins and 4 nominations." and done "answered"', "He has 5 wins and 4 nominations."),
        ("The task is to write every X Y on the 0-1000 grid. He has 5 wins.", "He has 5 wins."),
        ("The user wants the area. The area is 12.", "The area is 12."),
        ("I am done with it.", "I am done with it."),
        ('He said "done" and left.', 'He said "done" and left.'),
    ],
)
def test_no_commands_or_instructions_in_an_answer(text, shown):
    assert clean.without_commands(text) == shown


DRAFT = "The length is 4. Wait, let me re-calculate. The integral from 0 to 2 of 3 gives 6. Let me re-read the options. So the answer is 6, choice B."


def test_second_thoughts_are_written_out_of_it():
    model = Model("The integral from 0 to 2 of 3 is 6, so the answer is choice B.")
    assert (
        asyncio.run(clean.clean(model, DRAFT, "solve it"))
        == "The integral from 0 to 2 of 3 is 6, so the answer is choice B."
    )
    # Another result than the draft's: only the doubts go.
    cut = asyncio.run(clean.clean(Model("The answer is 99, choice D, for sure."), DRAFT, "solve it"))
    assert "Wait" not in cut and "re-read" not in cut and "the answer is 6, choice B" in cut


def test_a_clean_answer_costs_nothing():
    model = Model()
    assert asyncio.run(clean.clean(model, "The area is 12.", "solve it")) == "The area is 12." and not model.asked
    assert not clean.thinks_aloud("You have to wait for the bus. Actually it is 12. Let me know if you want more.")


@pytest.mark.parametrize(
    "task, words",
    [
        ("On this courses page, I want you to find ECE 20002.", "ECE 20002"),
        ("Find Linear Algebra on this page and open it", "Linear Algebra"),
        ("Scroll down and find me a video posted five months ago", ""),
        ("scroll down until you find the red shoes", ""),
    ],
)
def test_a_name_is_searched_with_the_browsers_own_find(task, words):
    assert words_on_page(task) == words


def test_what_scrolled_behind_the_header_is_not_clicked():
    logo, link = button("", 17, 101, 220, 58, "AXLink"), button("Question 2 Surface ID", 33, 122, 338, 68, "AXLink")
    assert cards.covered(link, 112, 142, [logo, link], 1018) and not cards.covered(link, 300, 180, [logo, link], 1018)
    star = button("Mark question 2 as favorite", 317, 130, 37, 37)  # in the row, not over it
    assert not cards.covered(link, 330, 150, [link, star], 1018)


def test_the_result_that_was_picked_and_not_one_like_it():
    links = [
        button(t, role="AXLink", w=300)
        for t in (
            "Jordan Reed (@jordantwu) - Instagram",
            "Jordan Reed - IMDb https://www.imdb.com",
            "Jordan Reed | FilmFreeway",
        )
    ]
    assert steps.closest_link(links, "Jordan Reed - IMDb") is links[1]
    assert steps.closest_link(links, "The tallest building in the world") is None


def test_a_question_and_then_a_video():
    task = "Find out what Jordan REED's 2025 short film is and then pull it up on YouTube."
    assert steps.then_a_video(task) == "Find out what Jordan REED's 2025 short film is" and steps.starts_with_search(
        task
    )
    assert not steps.then_a_video("Look up cats on YouTube") and not steps.asks_the_web("find funny cats on YouTube")


def test_a_check_for_a_person_is_left_to_the_user(monkeypatch):
    from brain_host import as_brain_host
    from test_brain import _live

    as_brain_host(monkeypatch, "macos")
    script = ['note "An IMDb security check page. I need to bypass this check first."\nclick 500 400 "Begin"\n']
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.brief = True
    result = asyncio.run(brain.run("Find the film on that page"))
    assert result.status == "asked" and result.summary == steps.ROBOT_WORDS and not brain._ran


# ------------------------------------------------- 20 December: "Quit Apple TV"
@pytest.mark.parametrize(
    "said, line",
    [
        ("Quit Apple TV.", 'quit "TV"'),
        ("quit the Apple TV app", 'quit "TV"'),
        ("open Apple Music", 'open "Music"'),
        ("quit VLC", 'quit "VLC"'),
        ("open apple store", 'open "apple store"'),  # no app of Apple's on the Mac
    ],
)
def test_apples_own_apps_go_by_the_name_macos_has(said, line):
    intent = instant.match(said, platform="macos", app="Orion")
    assert f'{intent.kind} "{intent.text}"' == line
    # The same for a line the model writes, in the text that is sent, too.
    written = parse_line(
        f'{intent.kind} "{said.rstrip(".").split(maxsplit=1)[1].removeprefix("the ").removesuffix(" app")}"'
    )
    assert written.raw == line and written.args["text"] == intent.text
