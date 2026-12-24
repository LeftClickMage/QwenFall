"""Everyday commands as they are spoken (wordings.py, instant.py), 22 December: "um, set the volume to, like, half" was
read by no rule, and "minimize this window" took the model several seconds."""

import json
from pathlib import Path

import pytest

from routes import route

from qwenfall import instant
from qwenfall import reword as rw
from qwenfall.brain import answers
from qwenfall.wordings import without_ums

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "everyday_wordings.jsonl").read_text().splitlines()]


def test_every_wording_is_the_plain_command():
    wrong = [(r["said"], got) for r in ROWS if (got := route(without_ums(r["said"]))) != route(r["plain"]) or got is None]
    assert len(ROWS) > 180 and not wrong


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("um, set the volume to, like, half", "set the volume to half"),
        ("go to this... uh, YouTuber's channel", "go to this YouTuber's channel"),
        ("scroll... scroll down", "scroll down"),
        ("open github dot com", "open github.com"),
        ("ok can u pause the uh video real quick", "ok can u pause the video real quick"),
        # "Like" that means something, and words that are to be written
        ("find videos like MrBeast's", "find videos like MrBeast's"),
        ("like this video", "like this video"),
        ("copy my files, like the essay, to Documents", "copy my files, like the essay, to Documents"),
        ("make a note that says um, hello", "make a note that says um, hello"),
        ("type um, like, hello", "type um, like, hello"),
        ("Um, type hello", "type hello"),
        ('search for "um, like, what"', 'search for "um, like, what"'),
        ("hmm", "hmm"),
        ("Open Safari, then open Notes", "Open Safari, then open Notes"),
    ],
)
def test_ums_go_and_words_stay(said, kept):
    assert without_ums(said) == kept


@pytest.mark.parametrize(
    ("said", "keys"),
    [("copy this", ("cmd", "c")), ("paste it here", ("cmd", "v")), ("select everything", ("cmd", "a")), ("redo that", ("cmd", "shift", "z")), ("minimize this window", ("cmd", "m")),
     ("go to the previous page", ("cmd", "[")), ("take me back to the last website", ("cmd", "[")), ("copy this question into my notes", None), ("select all the photos", None),
     ("copy the file", None)],
)  # fmt: skip
def test_one_key(said, keys):
    found = instant.match(said, platform="macos", app="Safari")
    assert (found and found.keys) == keys


@pytest.mark.parametrize(
    ("said", "words"),
    [("google how to solder", "how+to+solder"), ("search Google for the weather in Chicago", "the+weather+in+Chicago"), ("can you google who won the game last night?", "who+won+the+game+last+night"),
     ("search the web for cats and tell me the first one", None), ("Google it", None), ("google drive", None)],
)  # fmt: skip
def test_google(said, words):
    found = instant.match(said, platform="macos", app="Safari")
    assert (found and found.text) == (words and "https://www.google.com/search?q=" + words)


def test_minimize_is_a_macs_key():
    assert instant.match("minimize this window", platform="windows", app="Chrome") is None


@pytest.mark.parametrize(("said", "plain"), [("replay the last 10 seconds", "go back 10 seconds"), ("play the last thirty seconds again", "go back 30 seconds"), ("jump to the center of this video", "skip to the middle of the video"),
    ("exit fullscreen asap", "exit fullscreen"), ("open Messages real quick", "open Messages"), ("hit YouTube for Sony FS7 tutorial", "search YouTube for Sony FS7 tutorial"), ("hit up Google for ring fields", "search Google for ring fields")])  # fmt: skip
def test_the_same(said, plain):
    assert route(said) == route(plain) is not None


@pytest.mark.parametrize(
    ("text", "said", "want"),
    [("hit up the third video", "next video", "play the third video on this page"), ("replay those last 10 seconds for him", "restart the video", ""),
     ("get me Google with ring fields", "search YouTube for ring fields", "search Google for ring fields"), ("get the second one going", "resume the video", "play the second video on this page")],
)  # fmt: skip
def test_the_small_model_drops_nothing(text, said, want):
    assert rw.checked(text, said) == want


@pytest.mark.parametrize(
    ("said", "lookup", "knows"),
    [("What are the opening hours for Blue Bean Coffee on 5th street?", True, False), ("What time does the campus library close on Fridays?", True, False), ("Price check on Sony headphones", True, False),
     ("Tell me the score of the Mets game", True, False), ("Is it going to rain during my walk to class?", True, False), ("Give me a quick update on the local news", True, False),
     ("What is the weather forecast for the weekend?", True, False), ("Open the weather app", False, False), ("Write a formal email to Dr. Aris about the research internship", False, False),
     ("Give me an overview of this research paper", False, False), ("Research the history of the FS7", True, False), ("Define the term photosynthesis", False, True),
     ("Define the highlighted text", False, False), ("What is the capital of Kazakhstan", False, True), ("What time does my class start", False, False), ("text Sam that the store is open today", False, False)],
)  # fmt: skip
def test_looked_up_or_known(said, lookup, knows):
    assert (answers.wants_lookup(said), answers.from_knowledge(said)) == (lookup, knows)


@pytest.mark.parametrize(("said", "kept"), [("Hey Siri, what is the capital of Kazakhstan", "what is the capital of Kazakhstan"), ("Siri, turn it down", "turn it down"), ("Hey Siri write a note that says um hi", "write a note that says um hi"),
    ("Open Siri settings", "Open Siri settings"), ("Google how to solder", "Google how to solder"), ("pause the video, Alexa", "pause the video")])  # fmt: skip
def test_other_assistants_names(said, kept):
    assert without_ums(said) == kept


def test_let_somebody_know_is_a_message():
    assert answers.chat_with("Let Liam know that I am headed to the cafe now") == "Liam"
    assert not answers.chat_with("Let me know when it is done") and not answers.chat_with("let them know I am late")


def test_wordings_of_the_second_night_batch():
    """22 December, 06:00: a batch nobody had seen, 214 wordings."""
    from routes import route

    from qwenfall.wordings import without_ums

    def go(text, app="Safari"):
        r = route(without_ums(text), app)
        return r and (r[1], r[3] or r[2])

    for said, want in {
        "open notes now": ("open", "notes"),
        "make volume the max": ("volume", "=100"),
        "turn it up to max volume": ("volume", "=100"),
        "set it to volume 10": ("volume", "=100"),
        "turn volume down small": ("volume", "=25"),
        "turn it up to eleven": ("volume", "=100"),
        "turn it down to 20": ("volume", "=20"),
        "can u undo": ("press", ("cmd", "z")),
        "new window": ("press", ("cmd", "n")),
        "open an incognito window": ("press", ("cmd", "shift", "n")),
        "reset the zoom": ("press", ("cmd", "0")),
        "bookmark this page": ("press", ("cmd", "d")),
        "play at 1.5 speed": ("video", "speed 1.5"),
        "set the speed to 1.25": ("video", "speed 1.25"),
        "search amazon for x q d card reader": ("open", "https://www.amazon.com/s?k=xqd+card+reader"),
    }.items():
        assert go(said) == want, said
    assert go("new window", "Finder") is None
    assert go("open an incognito window", "Firefox") == go("open a private window", "Zen") == ("press", ("cmd", "shift", "p"))
    assert go("open a private window", "Safari") == ("press", ("cmd", "shift", "n"))
    assert route(without_ums("copy all the clips from the f s seven card to Movies"))[0] == "files"
    assert without_ums("type x q d card") == "type x q d card"  # words to write stay


def test_courteous_wordings():
    """22 December, third batch: an older person who is polite and explains what they see."""
    same = {
        "turn off captions": ["Would you mind turning off the captions?", "I don't need the captions anymore, thank you."],
        "close this tab": ["Please close this little tab I am looking at.", "Would you mind closing this tab?"],
        "reload the page": ["Could you please refresh this page I am looking at?", "Would you please make this page reload for me?"],
        "minimize this window": ["Please minimize this window that is open."],
        "open Finder": ["Would you be so kind as to open the Finder for me?", "I need to open the Finder, if you wouldn't mind."],
        "play at 1.5 speed": ["Could you play this at one point five speed, please?", "Please set the speed to one point five, thank you."],
        "fullscreen": ["I would like to see this in fullscreen, please.", "Can you make the screen full, please?"],
        "scroll down a lot": ["please move the page down a lot"],
        "bookmark this page": ["Could you please mark this page as a bookmark for me?", "Would you please save this website to my bookmarks?"],
        "search Google for internships in Indianapolis": ["Please go to Google and search for internships in Indianapolis.", "I would like you to look on Google for internships in Indianapolis."],
        "pause the video": ["Please pause the movie so I can take a break."],
    }  # fmt: skip
    for plain, said in same.items():
        for text in said:
            assert route(without_ums(text)) == route(plain) is not None, text
    for text in ("tell Anna I would like her to close this tab", "go to Amazon and find my last order", "write a note that says please close the window, thank you"):
        assert route(without_ums(text)) is None, text


def test_the_downloads_folder_in_other_words():
    for text in ("Could you please show me the list of things I have downloaded?", "I would like to see my downloads folder, please.", "Please show me the files that have been downloaded to this computer."):
        assert route(without_ums(text)) == route("show my downloads"), text
    assert route("show me the essay I downloaded") != route("show my downloads")


def test_news_is_no_question_about_the_video_and_thanks_stay_in_a_message():
    from qwenfall.brain.video_asks import video_ask

    assert video_ask("Did the Blue Jays win their game last night?") is None
    assert video_ask("did the guy fix the engine?") is not None
    assert video_ask("go to the part where the comments are") is None
    for text in ("Tell Anna thank you", "play Yes, Please", "make a folder called Thanks", "ask Gemini if that's okay", "send Dana a message that says yes, please"):
        assert without_ums(text) == text
