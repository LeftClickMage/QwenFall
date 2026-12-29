""" "Find all Netflix approved cameras": a complete list to be looked up on the web, with or without a document (27 December)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tantis.product_asks import list_ask, product_ask

W = "Word"

# (what is said, subject, into)
YES = [
    ("Find all Netflix approved cameras", "Netflix approved cameras", ""),
    ("Find all iPhones that are currently supported with the new software update", "iPhones that are currently supported with the new software update", ""),
    ("Find all iPhones that are currently supported with the new software update and put them in Word with a photo of each", "iPhones that are currently supported with the new software update", W),
    ("List all US national parks in a Word document", "US national parks", W),
    ("Find all Raspberry Pi models and their prices", "Raspberry Pi models", ""),
    ("Make me a list of every Netflix approved camera in Word", "Netflix approved camera", W),
    ("What are all the national parks in Utah?", "national parks in Utah", ""),
    ("find all netflix approved cameras", "netflix approved cameras", ""),
    ("um can you uh find all the Netflix approved cameras for me", "Netflix approved cameras", ""),
    ("find me all the Netflix approved cameras please", "Netflix approved cameras", ""),
    ("Can you find every Netflix approved lens?", "Netflix approved lens", ""),
    ("search the web for all Netflix approved cameras", "Netflix approved cameras", ""),
    ("go online and find all the cameras that Netflix approves", "cameras that Netflix approves", ""),
    ("show me all the iPhones that support iOS 27", "iPhones that support iOS 27", ""),
    ("which are all the phones that support Wi-Fi 7", "phones that support Wi-Fi 7", ""),
    ("which iPhones are all supported by iOS 27", "iPhones that are supported by iOS 27", ""),
    ("what are all of the Apple Watch models", "Apple Watch models", ""),
    ("what're all the Kindle models", "Kindle models", ""),
    ("give me a list of all the Harry Potter books", "Harry Potter books", ""),
    ("give me the complete list of Studio Ghibli movies", "Studio Ghibli movies", ""),
    ("I want a full list of Nintendo Switch games", "Nintendo Switch games", ""),
    ("a complete list of Olympic host cities", "Olympic host cities", ""),
    ("list of all US presidents", "US presidents", ""),
    ("list every country in Europe", "country in Europe", ""),
    ("list all the states in the US and their capitals", "states in the US", ""),
    ("find all the Costco locations in Colorado", "Costco locations in Colorado", ""),
    ("find all the colleges in Boston", "colleges in Boston", ""),
    ("get me all the Trader Joe's stores in Oregon", "Trader Joe's stores in Oregon", ""),
    ("show all the Tesla superchargers near Denver", "Tesla superchargers near Denver", ""),
    ("compile a list of every Pokemon starter", "Pokemon starter", ""),
    ("put together a list of all the MacBooks that run macOS 27", "MacBooks that run macOS 27", ""),
    ("make a list of all the Android phones with a headphone jack", "Android phones with a headphone jack", ""),
    ("make a table of all the Sony full frame cameras in Pages", "Sony full frame cameras", "Pages"),
    ("create a document of every Marvel movie in order in Word", "Marvel movie", W),
    ("write a list of all the Oscar best picture winners in a google doc", "Oscar best picture winners", "Google Docs"),
    ("In Word, list all the national parks in California", "national parks in California", W),
    ("open Word and list all the Zelda games", "Zelda games", W),
    ("find all the Lego Star Wars sets and put them in notes", "Lego Star Wars sets", "Notes"),
    ("find all cameras approved by Netflix", "cameras approved by Netflix", ""),
    ("find all USB-C iPads", "USB-C iPads", ""),
    ("what are all the Disney parks around the world", "Disney parks around the world", ""),
    ("find all the car models that Toyota sells", "car models that Toyota sells", ""),
    ("show me every iPhone ever made", "iPhone ever made", ""),
    ("List all NBA teams", "NBA teams", ""),
    ("find all the F1 races in 2027", "F1 races in 2027", ""),
    ("list each and every Star Trek series", "Star Trek series", ""),
    ("find all dog breeds that don't shed", "dog breeds that don't shed", ""),
    ("what are all the Citizen ProMaster watches", "Citizen ProMaster watches", ""),
    ("tell me all the airports in Hawaii", "airports in Hawaii", ""),
    ("look up all the Dyson vacuums", "Dyson vacuums", ""),
    ("pull up all GoPro cameras under $300", "GoPro cameras", ""),
    ("I need a list of all the wonders of the world", "wonders of the world", ""),
    ("find all the streaming services that offer 4K", "streaming services that offer 4K", ""),
    ("find all video game consoles made by Sega", "video game consoles made by Sega", ""),
    ("gather all the Framework laptop models", "Framework laptop models", ""),
    ("hey can you list all the Great Lakes", "Great Lakes", ""),
    ("find all Sony lenses for my class", "Sony lenses", ""),
    ("Find every Nikon Z mount lens and its price", "Nikon Z mount lens", ""),
    ("list all Seven Wonders of the ancient world", "Seven Wonders of the ancient world", ""),
    ("find all the Apple TV plus shows", "Apple TV plus shows", ""),
]

NO = [
    "find all my photos",
    "find all the files",
    "find all PDF files",
    "find all the large files on my Mac",
    "show me all my emails from Sam",
    "list all unread emails",
    "find all messages about the trip",
    "close all tabs",
    "close all the other windows",
    "show all open tabs",
    "show all the windows",
    "list all the apps that are open",
    "list every app on my computer",
    "find all my notes about Japan",
    "show all bookmarks",
    "find all contacts named John",
    "show me all the events this week",
    "show all my reminders",
    "list all reminders for tomorrow",
    "find all the links on this page",
    "click all the buttons",
    "find all the errors on the page",
    "find all the typos in the document",
    "find every instance of the word the",
    "find all the words on the screen",
    "what are all the options here",
    "find all the cameras in this video",
    "in this video, find all the cameras he uses",
    "list all the apps you mentioned",
    "list all the lenses he recommends",
    "list each app and what it does",
    "what are all the Netflix cameras you just listed",
    "find all the prices on this page",
    "on this page find all the Netflix cameras",
    "select all the text",
    "select all",
    "delete all the emails",
    "find and delete all the duplicates",
    "find all the duplicates and delete them",
    "make all the windows vanish",
    "make every window smaller",
    "put all the windows side by side",
    "get rid of all these windows",
    "move all the Netflix files to a folder",
    "find all solutions of x^2=4",
    "find all the zeros",
    "find all the roots of the polynomial",
    "list all factors of 12",
    "list all prime numbers under 100",
    "find all values of x",
    "find all the functions in this file",
    "list all git branches",
    "find all the Python imports",
    "list all the commits",
    "research all the Netflix approved cameras",
    "find all the videos about cameras",
    "play all the Taylor Swift songs",
    "show all the YouTube videos from this channel",
    "add all the Lego sets to my cart",
    "buy all the Zelda games",
    "email me a list of all national parks",
    "send Sam all the Raspberry Pi models",
    "make a spreadsheet of all iPhones",
    "how do I find all Netflix approved cameras",
    "where are all the national parks",
    "are all iPhones waterproof",
    "why are all the cameras so expensive",
    "find the Netflix approved cameras page",
    "find the cheapest camera",
    "what are the national parks like",
    "list all countries",
    "show me all of them",
    "find all of it",
    "show all",
    "find all",
    "turn off all the alarms",
    "read all the comments",
    "show all hidden files",
    "find all the screenshots from today",
    "what are all the things you can do",
    "what are all your commands",
    "show me all of my downloads",
    "list all the songs in my library",
    "that is all the cameras",
    "Name all the bones in the hand.",
    "all done",
    "",
]


@pytest.mark.parametrize("said,subject,into", YES)
def test_read(said, subject, into):
    ask = list_ask(said)
    assert ask is not None
    assert (ask.subject, ask.into) == (subject, into)


@pytest.mark.parametrize("said", NO)
def test_not_read(said):
    assert list_ask(said) is None


@pytest.mark.parametrize(
    "said,photo,price,also",
    [
        ("find all Raspberry Pi models and their prices", False, True, ()),
        ("List all US national parks with a photo and the state of each in Word", True, False, ("state",)),
        ("find all the Pixar movies and when each came out", False, False, ("release date",)),
        ("find all the Canon cameras with photos, prices and release dates", True, True, ("release date",)),
        ("list all the US states with their capitals and population", False, False, ("capital", "population")),
        ("make a list of all photo printers", False, False, ()),
    ],
)
def test_wanted_of_each(said, photo, price, also):
    ask = list_ask(said)
    assert (ask.photo, ask.price, ask.also) == (photo, price, also)


def test_a_product_ask_is_one():
    said = "Make a Word document of all the Lego Star Wars sets with a photo of each and the price"
    assert list_ask(said) == product_ask(said) and list_ask(said).photo and list_ask(said).price


def test_earlier_wordings_are_not_read():
    data = Path(__file__).parent / "data"
    said = [json.loads(line).get("said") for f in sorted(data.glob("*.jsonl")) if f.name not in ("doc_wordings_dec27.jsonl", "find_wordings_dec28.jsonl") for line in f.read_text().splitlines() if line.strip()]
    said += [line for f in sorted(data.glob("*wordings*.txt")) for line in f.read_text().splitlines() if line and not line.startswith("#")]
    assert [s for s in said if s and list_ask(s)] == []


@pytest.mark.parametrize(
    "said",
    ["find all " + "a " * 240, "find all " + "of " * 160, "all" + " " * 480 + "x", "find " + "all the " * 60, "list all " + ", " * 240, "list all x " + "with a " * 70,
     "list all x " + "a, and " * 68, "find all " + "like, " * 79, "what " + "are " * 120 + "all", "i want " * 70 + "all"],
)
def test_quick(said):
    start = time.perf_counter()
    for _ in range(20):
        list_ask(said[:500])
    assert (time.perf_counter() - start) / 20 < 0.005
