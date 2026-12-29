"""29 December: "what day is it today" opened the Calendar and scrolled in it, "what files are in my Downloads" was read off the
screen with names the model got wrong. The Mac knows both by itself (at_once.py, files.listing)."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tantis import chores, files
from tantis.at_once import _digits, answer
from tantis.wordings import without_ums

NOW = datetime(2026, 12, 29, 14, 5, tzinfo=timezone(timedelta(hours=-5)))
SAID = [json.loads(line) for line in (Path(__file__).parent / "data" / "told_wordings_dec29.jsonl").read_text().splitlines()]


def read_as(said):
    if (chore := chores.asked(said)) is not None:
        return chore.kind if chore.kind == "told" else "none"
    return "folder" if files.listing(without_ums(said)) else "none"


@pytest.mark.parametrize("want", ["told", "folder", "none"])
def test_the_wordings_of_gemma(want):
    wrong = [r["said"] for r in SAID if r["want"] == want and read_as(r["said"]) != want]
    assert not wrong


@pytest.mark.parametrize(
    "said, told",
    [
        ("What day is it today?", "Today is Tuesday, December 29, 2026."),
        ("what time is it", "It is 2:05 PM."),
        ("what time is it in Tokyo", "It is 4:05 AM in Tokyo, tomorrow."),
        ("what time is it in London right now?", "It is 7:05 PM in London."),
        ("how many days until Christmas", "361 days until Saturday, December 25, 2027."),
        ("what day is July 4th twenty twenty-seven", "That is Sunday, July 4, 2027."),
        ("is it Tuesday today", "Yes, today is Tuesday, December 29, 2026."),
        ("is the 25th a Friday", "No, that is Monday, January 25, 2027."),
        ("what is 17 times 23", "17 \u00d7 23 = 391"),
        ("the sum of forty-two and thirteen", "42 + 13 = 55"),
        ("what is one hundred and five plus two", "105 + 2 = 107"),
        ("what is 15% of 80", "15% of 80 is 12."),
        ("what's a 20 percent tip on 64 dollars", "A 20% tip on $64.00 is $12.80, so $76.80 in all."),
        ("what is the square root of 144", "The square root of 144 is 12."),
        ("what is 5 divided by 0", "That is a division by zero, so it has no answer."),
        ("convert 10 miles to kilometers", "10 miles is about 16.09 kilometers."),
        ("what is 350 fahrenheit in celsius", "350 degrees Fahrenheit is about 176.7 degrees Celsius."),
        ("how many cups are in a gallon", "1 gallon is 16 cups."),
    ],
)
def test_the_answers(said, told):
    assert answer(said, NOW) == told


@pytest.mark.parametrize(
    "said",
    ["what time is the game", "lunch time", "what is 9/11", "555-1234", "5 dollars in euros", "what's on today", "what day is the exam", "what is today's news", "what is the date of the battle of Hastings",
     "is it a monday movie", "how many days are in my trip", "what is 3/4", "what is love", "time", "set a timer for ten minutes", "show the date column", "add 5 eggs to my list", "what is 2 to the power of 99999", ""],
)  # fmt: skip
def test_left_alone(said):
    assert answer(said, NOW) is None


def test_two_numbers_stay_two():
    assert _digits("forty-two and thirteen") == "42 and 13"
    assert _digits("three million two hundred thousand and seven") == "3200007"
    assert _digits("five five") == "5 5"


@pytest.fixture
def home(tmp_path):
    down = tmp_path / "Downloads"
    for name in ("Taxes", "Empty"):
        (down / name).mkdir(parents=True)
    for i, name in enumerate(("notes.txt", "Lab 1.pdf", "Lab 2.pdf", ".hidden")):
        (down / name).write_text("x")
        import os

        os.utime(down / name, (1_800_000_000 + i, 1_800_000_000 + i))
    return tmp_path


def told(home, said):
    return files.Files(home=home, finder=lambda _s: []).told(*files.listing(said))


def test_a_folder_is_told(home):
    listed = told(home, "what files are in my Downloads folder?")
    assert "Lab 1.pdf" in listed and "notes.txt" in listed and ".hidden" not in listed
    assert "2" in told(home, "how many PDFs are in my Downloads?") and "3" not in told(home, "how many PDFs are in my Downloads?")
    assert "Lab 2.pdf" in told(home, "whats the newest PDF in my downloads")


@pytest.mark.parametrize("said", ["show me the files in Downloads", "open my Downloads folder", "what's in this video", "what's in my cart", "what's on my screen", "what files are on my desktop and delete them", "the latest file", "the word count"])
def test_not_a_folder_question(said):
    assert files.listing(said) is None


def test_the_chore_of_a_phrase():
    assert chores.asked("Would you mind calculating fifteen plus twenty-seven?", NOW) == chores.Chore("told", value="15 + 27 = 42")
    assert chores.asked("set a timer for ten minutes", NOW).kind == "timer"
