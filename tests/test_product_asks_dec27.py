""" "A summary of the ProMaster series of citizen watches, a photo of each with its name and price, in Word" (27 December)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tantis.product_asks import ProductAsk, product_ask

W, P, G, N, T = "Word", "Pages", "Google Docs", "Notes", "TextEdit"

# (what is said, subject, into, summary, most, under)
YES = [
    ("Can you write me a summary of the ProMaster series of citizen watches? And I want a photo of each watch along with its name and price. In Word. In the Word app.", "the ProMaster series of citizen watches", W, True, 0, 0),
    ("can you uh write me a summary of the ProMaster series of citizen watches and i want like a photo of each watch along with its name and price in word", "the ProMaster series of citizen watches", W, True, 0, 0),
    ("Can you write me a summary of the ProMaster. series of citizen watches, with photos of each. In Word.", "the ProMaster series of citizen watches", W, True, 0, 0),
    ("um write me a summary of the citizen ProMaster series watches with a photo name and price of each in the word app", "the citizen ProMaster series watches", W, True, 0, 0),
    ("I want a photo of each one with its name and price. It's for the ProMaster series of Citizen watches. Put it in Word.", "the ProMaster series of Citizen watches", W, False, 0, 0),
    ("Make a Word document of all the Lego Star Wars sets with a photo of each and the price", "Lego Star Wars sets", W, False, 0, 0),
    ("make me a word doc of all the lego technic sets with pictures and prices", "lego technic sets", W, False, 0, 0),
    ("i want a list of every Seiko Prospex watch with pictures and prices in pages", "Seiko Prospex watch", P, False, 0, 0),
    ("give me a table of the top 10 Casio watches under $500 with photos and names, in a google doc", "Casio watches", G, False, 10, 500),
    ("Put together a catalog of the Dyson vacuum line with images, names and prices from their website", "the Dyson vacuum line", "", False, 0, 0),
    ("In Word, make me a document showing each iPhone model with its picture and price", "iPhone model", W, False, 0, 0),
    ("Write a document about five of the Nike Air Max shoes with a photo and price of each, for me please", "Nike Air Max shoes", "", False, 5, 0),
    ("find all the Stanley tumblers that they sell and give me their photos and prices", "Stanley tumblers", "", False, 0, 0),
    ("make a list of Sony headphones with prices and names in notes", "Sony headphones", N, False, 0, 0),
    ("show me all the Citizen Promaster watches with photos and prices", "Citizen Promaster watches", "", False, 0, 0),
    ("I need a Word doc with each Tudor watch and its price and a picture", "Tudor watch", W, False, 0, 0),
    ("Create a document of the IKEA Billy bookcase range with photos and prices", "the IKEA Billy bookcase range", "", False, 0, 0),
    ("make a doc with every Yeti cooler and a picture and price for each one", "Yeti cooler", "", False, 0, 0),
    ("Can you make a Word document with photos and prices of all the Canon mirrorless cameras", "Canon mirrorless cameras", W, False, 0, 0),
    ("find pictures and prices of all the Nike Dunk shoes and put them in Word", "Nike Dunk shoes", W, False, 0, 0),
    ("Write an overview of the Apple Watch lineup with a picture of each model and its price in Pages", "the Apple Watch lineup", P, True, 0, 0),
    ("give me a summary of the Bose headphone lineup with photos and prices in Word", "the Bose headphone lineup", W, True, 0, 0),
    ("I'd like a Word document listing the Garmin Fenix watches with their names, prices and photos", "the Garmin Fenix watches", W, False, 0, 0),
    ("please compile a list of Herman Miller chairs with images and prices into a Google Doc", "Herman Miller chairs", G, False, 0, 0),
    ("type up a list of all the PlayStation 5 controllers with photos and prices in TextEdit", "PlayStation 5 controllers", T, False, 0, 0),
    ("all the Hydro Flask bottles with a photo of each and the name and price, in word", "Hydro Flask bottles", W, False, 0, 0),
    ("in word i want every Vitamix blender with its picture and how much it costs", "Vitamix blender", W, False, 0, 0),
    ("can you put together a Word document of the best 5 robot vacuums with photos and prices", "robot vacuums", W, False, 5, 0),
    ("make a document of the 8 best mechanical keyboards under $150 with a picture of each and its price", "best mechanical keyboards", "", False, 8, 150),
    ("I want a document with photos of all the Milwaukee M18 drills and their prices", "Milwaukee M18 drills", "", False, 0, 0),
    ("list the Hot Wheels monster trucks with a photo and price for each in a word document", "the Hot Wheels monster trucks", W, False, 0, 0),
    ("find me all the Funko Pop Marvel figures with pictures and prices and make a Word doc", "Funko Pop Marvel figures", W, False, 0, 0),
    ("make a word document of Orient watches under 300 dollars with photos and names", "Orient watches", W, False, 0, 300),
    ("make a word document of Orient dive watches that are less than $1,200 with photos and prices", "Orient dive watches", W, False, 0, 1200),
    ("write up a document of gaming laptops $2k or less with pictures and prices", "gaming laptops", "", False, 0, 2000),
    ("Make a catalog of Le Creuset cookware with a picture, name and price of each piece in Word", "Le Creuset cookware", W, False, 0, 0),
    ("top ten Fossil watches with photos and prices in word please make a list", "Fossil watches", W, False, 10, 0),
    ("um so like make me a doc of all the um Crocs models with pictures and prices", "Crocs models", "", False, 0, 0),
    ("give me photos, names and prices of every Kindle that they sell, in Word", "Kindle", W, False, 0, 0),
    ("write me a description of the G-Shock collection with a photo of each watch and the price in Word", "the G-Shock collection", W, True, 0, 0),
    ("Could you please create a Word document that lists all the Weber grills with their photos and prices? Thank you.", "Weber grills", W, False, 0, 0),
    ("I need you to make a table of Anker power banks with images and specs", "Anker power banks", "", False, 0, 0),
    ("make a table of Samsung TVs with photos and specifications", "Samsung TVs", "", False, 0, 0),
    ("Get me a list of the Omega Seamaster models with pictures and their prices in a new document", "the Omega Seamaster models", "", False, 0, 0),
    ("open Word and make a list of all the Sonos speakers with a photo of each and its price", "Sonos speakers", W, False, 0, 0),
    ("write a document on the Traeger smokers with photos and prices", "the Traeger smokers", "", False, 0, 0),
    ("make me a list of the newest Roku devices with pictures and prices", "newest Roku devices", "", False, 0, 0),
    ("a word document with all the Squishmallows and their pictures and prices make it", "Squishmallows", W, False, 0, 0),
    ("Pull up every Tissot PRX with its photo and price and put it into a Word document", "Tissot PRX", W, False, 0, 0),
    ("Make a list of seven Logitech mice with a photo name and price for each in Word.", "Logitech mice", W, False, 7, 0),
    ("can you write a summary of the Ninja air fryers and include a picture and price of each one in word", "the Ninja air fryers", W, True, 0, 0),
    ("write me a summary of all the DJI drones. include photos and prices. use Word.", "DJI drones", W, True, 0, 0),
    ("In the Word app, I want the whole Patagonia fleece collection with photos, names and prices", "the whole Patagonia fleece collection", W, False, 0, 0),
    ("make a google doc of standing desks under $400 with photos and prices", "standing desks", G, False, 0, 400),
    ("Would you mind making a Word document of the Birkenstock sandals with pictures and prices", "the Birkenstock sandals", W, False, 0, 0),
    ("hey can you make a document with pictures of all the Stanley cups and how much they cost", "Stanley cups", "", False, 0, 0),
    ("I want a list of the Pokemon booster boxes with a picture of each and the price in a Word file", "the Pokemon booster boxes", W, False, 0, 0),
    ("make a word doc of all the dog beds that Casper sells with photos", "dog beds that Casper sells", W, False, 0, 0),
    ("document all the Apple iPad models with photos and prices in word", "Apple iPad models", W, False, 0, 0),
    ("Make a Word document of each of the Rolex Submariner models with a photo and the price of each", "Rolex Submariner models", W, False, 0, 0),
    ("find the 3 cheapest electric scooters with pictures and prices and put them in pages", "cheapest electric scooters", P, False, 3, 0),
    ("I want the names, prices and photos of all the Citizen ProMaster watches in a Word document", "Citizen ProMaster watches", W, False, 0, 0),
    ("what I want is a list of Citizen ProMaster watches with photos and prices in Word", "Citizen ProMaster watches", W, False, 0, 0),
    ("I want to see every Citizen ProMaster watch with a photo and price", "Citizen ProMaster watch", "", False, 0, 0),
    ("make a list of video game consoles with photos and prices", "video game consoles", "", False, 0, 0),
    ("make a Word doc of photo printers with prices and names", "photo printers", W, False, 0, 0),
    ("make a doc of every one of the Lego Botanicals sets with images and prices", "Lego Botanicals sets", "", False, 0, 0),
]

NO = [
    "how much is the Citizen Promaster Diver",
    "what is the price of the Seiko Prospex",
    "what's the name and price of this watch",
    "show me pictures of puppies",
    "show me photos of all the national parks",
    "find me a picture of the Citizen Promaster",
    "open Word",
    "open Word and Photos",
    "write a research paper on watches in Word",
    "research watches with photos and prices in Word",
    "Research the Citizen ProMaster series",
    "do some research on every Lego set with prices and names",
    "summarize this page in Word",
    "put this in Word",
    "put a photo of my dog in Word",
    "put the picture in a Word document",
    "insert a picture of a watch in Word",
    "make a Word document of all my photos with their names",
    "make a list of the photos on my Mac with their names and prices",
    "find all the pictures in my downloads folder and put them in a document",
    "make a document of the screenshots on the desktop with names",
    "rename all the photos in this folder by name",
    "open a website about the Citizen ProMaster watches with photos and prices",
    "make a website about all the Lego sets with photos and prices",
    "play a YouTube video about every Seiko watch with prices",
    "find a video of all the iPhones and their prices",
    "make a spreadsheet of all the Lego sets with photos and prices",
    "put every Casio watch with its price and picture into Excel",
    "make a Google Sheet of the Dyson vacuums with prices and names",
    "make a slideshow of the Nike shoes with photos and prices",
    "buy all the Lego sets with photos under $50",
    "add each Stanley cup to my cart with its picture and price",
    "order the watches in the picture list by price",
    "send Sam a list of all the Lego sets with photos and prices",
    "email me the names and prices of every watch",
    "text mom the photos and prices of the Yeti coolers",
    "share the document with the photos and prices",
    "print the list of names and prices",
    "write a story about watches with pictures in Word",
    "write an essay on the price of fame with pictures in Word",
    "write a letter to Sam with photos of all the watches and prices",
    "make a table of numbers in Word",
    "make a table of prices and costs",
    "how do I add a photo of each product in Word",
    "how can I make a list of products with photos and prices in Word",
    "what is the best way to put pictures and prices in a document",
    "is there a document with the names and prices",
    "write a summary of the ProMaster series of citizen watches in Word",
    "make a list of all the countries with photos in Word",
    "make a document of every US president with a picture and name",
    "create a doc with photos of all the dog breeds and their names",
    "give me a list of famous scientists with pictures in Word",
    "make a Word document with pictures of the planets and their names",
    "put a photo of the ProMaster Diver and its price in Word",
    "make a document with a picture of the Eiffel Tower",
    "take a photo of all the items and save it",
    "what are the names of the people in these pictures",
    "add prices to the document",
    "make the pictures in this document smaller",
    "Open TextEdit and close Photos.",
    "resize all the images in the document",
    "delete the photos and documents",
    "open the price list document with pictures",
    "read me the names and prices on the screen",
    "copy these names and prices into a document with the pictures",
    "make a presentation of the Apple products with photos and prices",
    "scroll down to the photos and prices",
    "compare the price of the two watches in this picture",
    "set a reminder to check watch prices",
    "",
    "photos",
]


@pytest.mark.parametrize("said,subject,into,summary,most,under", YES)
def test_read(said, subject, into, summary, most, under):
    assert product_ask(said) == ProductAsk(subject, into, summary, most, under)


@pytest.mark.parametrize("said", NO)
def test_not_read(said):
    assert product_ask(said) is None


def test_earlier_wordings_are_not_read():
    said = [json.loads(line).get("said") for f in sorted((Path(__file__).parent / "data").glob("*.jsonl")) if f.name != "doc_wordings_dec27.jsonl" for line in f.read_text().splitlines() if line.strip()]
    assert [s for s in said if s and product_ask(s)] == []


@pytest.mark.parametrize(
    "said",
    ["make doc photo " + ", " * 240, "photo price " + "a " * 240, "photo price make " + "of " * 160, "photo" + " " * 480 + "price x", "make photo price " + "all the " * 60, "make a photo price in " + "word " * 90,
     "photo price doc " + "1," * 240, "photo price doc under $" + "1" * 470, "make doc photo " + "with a " * 70, "make doc photo " + "a, and " * 68, "make doc photo price " + "like, " * 79],
)
def test_quick(said):
    took = []
    for _ in range(20):
        start = time.perf_counter()
        product_ask(said[:500])
        took.append(time.perf_counter() - start)
    assert min(took) < 0.005  # the fastest: the others also measure what else the computer does
