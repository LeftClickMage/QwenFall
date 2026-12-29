"""The owner, 28 December: the bubble had the whole answer of YouTube's Ask panel and the websites of the cards under it. "The
answer should be a very very summarized version, if the answer is very short, just copy it quickly. If the bubble says "answer in
ask panel" do not scroll back up to the video. If the answer was summarized or pasted into the bubble, then scroll back up."""

import asyncio
import time

import pytest
from test_ask_panel_dec26 import reading
from test_video_asks import Model

from tantis.brain import in_short, steps
from tantis.brain import video_asks as va

C = " Answer in a concise way."
CAMERA = "What camera is the video talking about?"
FOOT = "AI can make mistakes, so double-check it. "
SAID = [
    "The video is about the ", "Blackmagic Micro Cinema Camera", ", announced in 2015 for $995 as a compact, screenless rigged cinema camera (", "-", ").",
    " It features a Super 16mm sensor (12.48mm x 7.02mm), an active Micro Four Thirds lens mount, and records up to 1080p60 in ProRes or CinemaDNG RAW (", "-", ").",
]  # fmt: skip
CARDS = [
    "Blackmagic Drops Prices on PYXIS 6K and Cinema Camera 6K", "leagueoffilmmakers.com", "Blackmagic Micro Cinema Camera Specs | PDF | Computing - Scribd", "scribd.com",
    "Blackmagic Micro Cinema Camera | Find a Cine System", "four-thirds.org", "Blackmagic Micro Cinema Camera Tech Specs - VideoExpert.eu", "videoexpert.eu",
    "Micro Studio Camera \u2013 Tech Specs - Blackmagic Design", "blackmagicdesign.com", "New footage and test of the $995 Blackmagic Micro Cinema Camera", "eoshd.com",
    "Blackmagic Design Announces Blackmagic Micro Cinema Camera", "blackmagicdesign.com", "Meet the Blackmagic Micro Cinema Camera, a Super 16 action...", "dpreview.com",
    "New from Blackmagic: 1080p Micro Cinema Camera, Micro Studio...", "nofilmschool.com", "When IS the Blackmagic Micro Studio Camera 4K G2 going... - Reddit", "reddit.com",
]  # fmt: skip
BARE = "The video is about the Blackmagic Micro Cinema Camera, announced in 2015 for $995 as a compact, screenless rigged cinema camera. It features a Super 16mm sensor (12.48mm x 7.02mm), an active Micro Four Thirds lens mount, and records up to 1080p60 in ProRes or CinemaDNG RAW."


# ------------------------------------------------------------------ the cards
@pytest.mark.parametrize("cards", [
    CARDS, CARDS[:2], ["Sources", *CARDS[:4]], [x for i in range(0, 8, 2) for x in (CARDS[i + 1], CARDS[i])], [f"{a} {b}" for a, b in zip(CARDS[::2], CARDS[1::2], strict=True)],
    [x if i % 2 == 0 else f"https://www.{x}/news" for i, x in enumerate(CARDS)], [x if i % 2 == 0 else f"{x} (opens in a new tab)" for i, x in enumerate(CARDS)],
    [x if i % 2 == 0 else f"{x} \u203a specs" for i, x in enumerate(CARDS)],
])  # fmt: skip
@pytest.mark.parametrize("foot", [[FOOT, "Learn more"], []])
def test_the_websites_under_the_answer_are_no_part_of_it(cards, foot):
    before = ["Ask about this video", "Title of the video", "36K"]
    assert va.gemini_answer([*before[:1], CAMERA + C, *SAID, *cards, *foot, *before[1:]], CAMERA + C, before) == BARE


def test_cards_after_a_list_without_full_stops():
    out = ["He uses three tools:", "\u2022", "a drill", "\u2022", "a saw", "\u2022", "a clamp", *CARDS[:6]]
    assert in_short.without_cards(out) == out[:7]


@pytest.mark.parametrize("said", [
    ["You can buy it at ", "example.com", "."], ["He sells presets.", "Get them on ", "example.com"], ["It is on his site.", "Visit", "example.com", "for the plans."],
    ["He names three sites:", "Figma", "figma.com", "Canva", "canva.com"], ["The tools are listed.", "\u2022", "Node.js", "\u2022", "Vue.js"], ["He writes it in Node.js. Then he tests it."],
    ["The code is on github.com/example/rig. It is free."], ["The discount works at example.com until Friday."], ["He shows two files.", "Notes.txt", "Main.py"],
    ["It starts at ", "0:42", " and ends at ", "1:10", "."], ["The Micro costs $995.", "The Pocket costs $1,295."], ["example.com"], ["He built two apps.", "example.com is the first, and he sold it."],
])  # fmt: skip
def test_a_site_that_the_answer_names_stays(said):
    assert in_short.without_cards(said) == said


# ------------------------------------------------------------------ which kind
LONG = " He goes on about it for a while and shows how it looks from the side, from below and in the dark."
KINDS = [
    # copied: nothing can be left out
    ("How much is it?", "$300", "copied"), ("Is it waterproof?", "No.", "copied"), ("Is it waterproof?", "Yes, up to 100 meters.", "copied"), ("Who made it?", "Clara Winslow made it in 1911.", "copied"),
    ("When does it come out?", "On March 14, 2027.", "copied"), ("What is the code?", "The code is RAVEN42.", "copied"), ("How many are there?", "5", "copied"), ("Where was it filmed?", "In Lisbon, Portugal.", "copied"),
    ("Which apps does he list?", "Figma, Canva and Notion.", "copied"), ("How much does it cost?", "The video does not mention the price.", "copied"), ("Explain the ending.", "He wakes up, and it was a dream.", "copied"),
    ("What is the difference between them?", "Only the color.", "copied"),
    # one sentence is enough
    (CAMERA, BARE, "short"), ("How much did he pay?", "He paid $1,200 for the car, which he had found on a farm." + LONG, "short"), ("Does he like it?", "Yes, he likes it a lot, above all the handle." + LONG, "short"),
    ("Who is the man in the hat?", "The man in the hat is Edgar Winslow." + LONG, "short"), ("When was it released?", "It was released on March 14, 2003." + LONG, "short"), ("Why did it break?", "It broke because the bolts had rusted." + LONG, "short"),
    ("What does he say about the battery?", "He says that the battery lasts 11 hours." + LONG, "short"), ("Which one is the winner?", "The blue one wins." + LONG, "short"), ("Where does he live?", "He lives on a boat in Lisbon." + LONG, "short"),
    ("How long does it take?", "It takes 45 minutes in the oven." + LONG, "short"), ("Is it worth it?", "No, it is not worth it at full price." + LONG, "short"), ("What lens does he use?", "He uses a 50mm lens." + LONG, "short"),
    ("How much does a transistor cost?", "The video does not mention how much a transistor costs. It is about how a small current controls a larger one between collector and emitter.", "short"),
    ("How many phones did he test?", "He tested 3 phones:\n- The first one is small\n- The second one is red\n- The third one is broken and stays in the box all the time", "short"),
    # of use only whole
    ("What is this video about?", BARE, "panel"), ("What's this about?", "It is about a camera.", "panel"), ("Summarize the video", BARE, "panel"), ("What are the main points?", BARE, "panel"), ("What are the key takeaways of this video?", BARE, "panel"),
    ("Give me a list of the 10 apps he talks about.", "Here they are:\n- Figma: drawing\n- Canva: posters\n- Notion: notes" + LONG, "panel"), ("How do I make the bread?", "First mix the flour and water." + LONG + " Then bake it for 45 minutes.", "panel"),
    ("What steps does he take?", "He first cleans it." + LONG + LONG, "panel"), ("Explain in detail how it works", "A small current opens it." + LONG + LONG, "panel"), ("Compare the two phones", "The first is lighter." + LONG + LONG, "panel"),
    ("What are the pros and cons?", "It is light." + LONG + LONG, "panel"), ("What's the difference between the two?", "The first is lighter." + LONG + LONG, "panel"), ("What ingredients are in the recipe?", "Flour, water, salt." + LONG + LONG, "panel"),
    ("What chapters does it have?", "Intro, rig, test." + LONG, "panel"), ("What topics does he cover?", "Light, sound." + LONG, "panel"), ("What does he recommend?", "He recommends:\n- a drill for the holes in the wall\n- a saw for the boards on the floor\n- a clamp that holds all of it", "panel"),
    ("Which phones are the best ones?", "The best are the Orlo 5 and the Veld 2." + LONG + LONG, "panel"),
]  # fmt: skip


@pytest.mark.parametrize("up", [True, False])  # the player is on the screen anyway, or not
@pytest.mark.parametrize("asked, said, kind", KINDS)
def test_what_the_bubble_says_and_where_the_page_goes(monkeypatch, asked, said, kind, up):
    page = reading(monkeypatch, [], lambda t: ([], []), "question", asked + C)
    model = page.provider = Model("none")  # it is no help: then a sentence of the answer
    noted = []

    async def shows():
        return up

    page._player_shows, page._log = shows, lambda *a, **kw: noted.append(kw)
    page._asks.down = 300
    lines = asyncio.run(page._from_panel(page._asks, said)).split("\n")
    if kind == "panel":
        name = steps.GEMINI_SUMMED if asked.startswith(("What is this", "What's this", "Summ", "What are the main", "What are the key", "What chapters", "What topics")) else steps.GEMINI_ANSWERED
        assert lines == [f'done "{name}"'] and page.answer == said and not model.asked
        return
    assert lines[-1] == 'done "answered"' and lines[-2].startswith("answer ") and lines[0].startswith("scroll "), lines
    text = lines[-2][8:-1]
    assert noted[-1]["how"] == ("copied" if kind == "copied" else "extract")
    if kind == "copied":
        assert text == said and not model.asked
    else:
        assert len(text) <= 130 and len(text) < len(said) and text.rstrip(".") in said.replace(" (", " (") and "- " not in text and len(model.asked) == 1


def test_the_page_goes_up_only_when_it_has_to(monkeypatch):
    page = reading(monkeypatch, [], lambda t: ([], []), "question", CAMERA + C)
    page.provider = Model("It is the Blackmagic Micro Cinema Camera.")
    assert asyncio.run(page._from_panel(page._asks, BARE)) == 'answer "It is the Blackmagic Micro Cinema Camera."\ndone "answered"'


def test_the_logged_question_from_the_page_to_the_bubble(monkeypatch):
    before = ["Ask about this video", "Title of the video", "36K"]
    page = reading(monkeypatch, [], [*before[:1], CAMERA + C, *SAID, *CARDS, FOOT, *before[1:]], "question", CAMERA + C, before=before)
    page.provider = Model("The video is about the Blackmagic Micro Cinema Camera.")
    lines = asyncio.run(page._about_video(page.frame, 5))
    assert 'answer "The video is about the Blackmagic Micro Cinema Camera."' in lines and "leagueof" not in lines
    assert page.kept_text == BARE and "leagueof" not in page.provider.asked[0]  # "put that into a note" gets all of it


# ------------------------------------------------------------------ the model is checked
@pytest.mark.parametrize("asked, said, short, good", [
    (CAMERA, BARE, "It is the Blackmagic Micro Cinema Camera.", True), (CAMERA, BARE, "The Blackmagic Micro Cinema Camera, for $995.", True), (CAMERA, BARE, "The Blackmagic Micro Cinema Camera, for $1,295.", False),
    (CAMERA, BARE, "It is the Canon Micro Cinema Camera.", False), (CAMERA, BARE, "It has a Super 35mm sensor.", False), (CAMERA, BARE, "It records up to 1080p60.", True), (CAMERA, BARE, "It records up to 1080p120.", False),
    ("When was it released?", "It was first released in Japan on March 14, 2003, and here in November.", "It was released in Japan on March 14, 2003.", True),
    ("When was it released?", "It was first released in Japan on March 14, 2003, and here in November.", "It was released in Japan on March 15, 2003.", False),
    ("How much did he pay?", "He bought it for $1,200 and spent another $850 on tires.", "He paid $1200 for it.", True), ("How much did he pay?", "He bought it for $1,200 and spent another $850 on tires.", "He paid \u20ac1,200 for it.", False),
    ("Does he like it?", "No, he does not like it, as the hinge squeaks.", "Yes, he likes it.", False), ("Does he like it?", "No, he does not like it, as the hinge squeaks.", "He likes the hinge.", False),
    ("Does he like it?", "No, he does not like it, as the hinge squeaks.", "No, the hinge squeaks.", True), ("Is it bigger?", "It has the same size, so it is not bigger.", "No, it has the same size.", True), ("Is it bigger?", "It has the same size, so it is not bigger.", "Yes, it is bigger.", False),
    ("How heavy is it?", "It weighs 16 kg with the case.", "It weighs 16 lb.", False), ("How many people were there?", "There were 48 people on board.", "Twelve people were on board.", False),
    ("What does it cost?", "The video does not mention the price.", "It costs a lot.", False), ("Why did it break?", "It broke because the bolts had rusted.", "Terrorists attacked it with hidden explosives.", False),
    ("Which one is the winner?", "The Orlo 3a is the value buy at $99. However, the Orlo 3 remains the better one.", "The Orlo 3a is the value buy.", False),
    ("Which one is the winner?", "The Orlo 3a is the value buy at $99. However, the Orlo 3 remains the better one.", "The Orlo 3a is the value buy, but the Orlo 3 is better.", True),
])  # fmt: skip
def test_nothing_is_said_that_the_panel_does_not_say(asked, said, short, good):
    text, how = asyncio.run(in_short.in_short(Model(short), asked + C, said + " " + "The rest is about the weather on that day."))
    assert (how == "model") is good, (text, how)
    assert good and text == short or not good and short not in text


def test_a_warning_after_it_is_not_left_out():
    said = "The Orlo 3a is named the value buy at $99 compared to the $179 Orlo 3, offering nearly the same features and a longer battery life. However, the Orlo 3 remains the better one overall."
    assert asyncio.run(in_short.in_short(Model("none"), "Which one is the winner?", said)) == ("", "")
    assert in_short.extract("What does it cost?", "It is sold for $99 in the shop of its maker, but only for members who have paid a yearly fee of $40 before the end of the month.") == ""


def test_a_slow_model_is_not_waited_for():
    class Slow(Model):
        async def stream(self, *a, **kw):
            await asyncio.sleep(5)
            yield "late"

    began = time.monotonic()
    text, how = asyncio.run(in_short.in_short(Slow("x"), CAMERA, BARE, within=0.1))
    assert (text, how) == ("The video is about the Blackmagic Micro Cinema Camera.", "extract") and time.monotonic() - began < 1


def test_a_stop_while_it_is_shortened_says_nothing(monkeypatch):
    page = reading(monkeypatch, [], lambda t: ([], []), "question", CAMERA + C)
    page.provider, page._stopping = Model("It is the Blackmagic Micro Cinema Camera."), lambda: True
    assert asyncio.run(page._from_panel(page._asks, BARE)) == ""


def test_one_who_should_get_it_is_still_told_of(monkeypatch):
    page = reading(monkeypatch, [], lambda t: ([], []), "question", CAMERA + C, sends="Nora")
    page.provider = Model("It is the Blackmagic Micro Cinema Camera.")
    assert "Nora" in asyncio.run(page._from_panel(page._asks, BARE))


def test_live_what_camera_is_this():
    """28 December, 14:21, live: the model slept, and no part of the first sentence was safe, so it stayed in the panel."""
    said = (
        "The video is about the Blackmagic Micro Cinema Camera, a compact, screenless rigged camera introduced in 2015 for just under $1,000. "
        "It features a Super 16 sensor, an active Micro Four Thirds mount, and up to 1080p60 recording in ProRes or CinemaDNG RAW."
    )
    assert in_short.extract("What camera is this?", said) == "The video is about the Blackmagic Micro Cinema Camera."
    # What the sentence says comes after it: not cut.
    long = "The Blackmagic Micro Cinema Camera, a compact and screenless rigged camera from the year 2015, costs just under $1,000 in most of the shops."
    assert in_short.extract("What does it cost?", long) == ""
    listed = "The kit has a Super 16 camera, a monitor, a battery plate, a cage and a set of three lenses that he bought second hand from a friend."
    assert in_short.extract("What is in the kit?", listed) == ""
