""" "Write a report on sleep", "a one-page summary of black holes in Word": the three kinds of document (27 December)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tantis.report_asks import ReportAsk, report_ask
from tantis.research_asks import asks

W, P, G, N, T = "Word", "Pages", "Google Docs", "Notes", "TextEdit"
R, S = "report", "summary"
SLEEP = "the effects of caffeine on sleep"

# (what is said, kind, subject, into)
YES = [
    (f"Write a report on {SLEEP}", R, SLEEP, ""),
    (f"write a report about {SLEEP} in Word", R, SLEEP, W),
    (f"Can you write me a short report on {SLEEP}?", R, SLEEP, ""),
    ("make a report on black holes", R, "black holes", ""),
    ("create a report about the French Revolution in Pages", R, "the French Revolution", P),
    ("generate a detailed report on electric cars", R, "electric cars", ""),
    ("prepare a report on the history of the Internet for my boss", R, "the history of the Internet", ""),
    ("put together a report on renewable energy in a Google Doc", R, "renewable energy", G),
    ("do a report on volcanoes for my class", R, "volcanoes", ""),
    ("I need a report on inflation for school", R, "inflation", ""),
    ("I need a two-page report about coral reefs with pictures", R, "coral reefs", ""),
    ("I want a 3 page report on the Roman Empire with sources", R, "the Roman Empire", ""),
    ("I'd like a brief report on sleep apnea", R, "sleep apnea", ""),
    ("write a report on vaccines with sources", R, "vaccines", ""),
    ("write a report on vaccines using several websites", R, "vaccines", ""),
    ("Write a briefing on the housing market", R, "the housing market", ""),
    ("make me a briefing on quantum computing in TextEdit", R, "quantum computing", T),
    ("give me a report on the stock market", R, "the stock market", ""),
    ("write up a report on honey bees", R, "honey bees", ""),
    ("write a write-up on the new tax rules", R, "the new tax rules", ""),
    ("make a write up about sourdough bread in notes", R, "sourdough bread", N),
    ("In Word, write a report on photosynthesis", R, "photosynthesis", W),
    ("open Word and write a report on the Great Depression", R, "the Great Depression", W),
    ("write a report in Word about the causes of World War I", R, "the causes of World War I", W),
    ("write a report on dolphins and put it in Word", R, "dolphins", W),
    ("write a report on dolphins, then save it in a Google Doc", R, "dolphins", G),
    ("make a Word report on the economy of Japan", R, "the economy of Japan", W),
    ("create a Google Docs report on space tourism", R, "space tourism", G),
    ("make a Word document with a report on jet engines", R, "jet engines", W),
    ("write a report on the video game industry", R, "the video game industry", ""),
    ("write a report comparing solar and wind power", R, "comparing solar and wind power", ""),
    ("write a report explaining how vaccines work", R, "explaining how vaccines work", ""),
    ("write a report on how airplanes fly, about two pages", R, "how airplanes fly", ""),
    ("write a report that is three pages long about the ocean", R, "the ocean", ""),
    ("write a report on the ocean. Make it two pages.", R, "the ocean", ""),
    ("write a report on the ocean, keep it short please", R, "the ocean", ""),
    ("um can you like uh write a report on um tigers", R, "tigers", ""),
    ("yo so like can u just write a report on sleep for me real quick", R, "sleep", ""),
    ("Hey, could you please prepare a report regarding cyber security? Thank you.", R, "cyber security", ""),
    ("write a report on global warming for my science class in Pages with pictures", R, "global warming", P),
    ("Draft a report on remote work", R, "remote work", ""),
    ("compose a report concerning water pollution in the Word app", R, "water pollution", W),
    ("type up a report on the Silk Road", R, "the Silk Road", ""),
    ("make a report of the causes of the Civil War", R, "the causes of the Civil War", ""),
    ("write a report on the health effects of social media on teenagers", R, "the health effects of social media on teenagers", ""),
    ("write a report on the book Dune", R, "the book Dune", ""),
    ("write a report on the economy this year", R, "the economy this year", ""),
    ("write a report on images and text in advertising", R, "images and text in advertising", ""),
    ("write a report on supply and demand", R, "supply and demand", ""),
    ("write a report about word choice", R, "word choice", ""),
    ("write a report on changes in word usage", R, "changes in word usage", ""),
    ("help me write a report on penguins", R, "penguins", ""),
    ("write a report on the telephone and put it in a document", R, "the telephone", ""),

    ("write a summary of black holes in Word", S, "black holes", W),
    ("give me a summary of black holes in a document", S, "black holes", ""),
    ("make a one-page summary of the French Revolution as a doc", S, "the French Revolution", ""),
    ("write a summary of the theory of relativity in a new document", S, "the theory of relativity", ""),
    ("create a summary document about nuclear fusion", S, "nuclear fusion", ""),
    ("make a summary doc on the Cold War", S, "the Cold War", ""),
    ("make me a Word document with a summary of the Apollo program", S, "the Apollo program", W),
    ("make a doc summarizing the rules of cricket", S, "the rules of cricket", ""),
    ("create a Google Doc with an overview of machine learning", S, "machine learning", G),
    ("I need an overview of the stock market in Pages", S, "the stock market", P),
    ("put together an overview of Stoicism in a Google Doc", S, "Stoicism", G),
    ("prepare a one-pager on heat pumps in Word", S, "heat pumps", W),
    ("make a one pager about the keto diet as a document", S, "the keto diet", ""),
    ("I want a 1-pager on lithium batteries in TextEdit", S, "lithium batteries", T),
    ("write a summary of jazz history in notes", S, "jazz history", N),
    ("write a brief overview of the water cycle in a new note", S, "the water cycle", N),
    ("make a new note with a summary of the Ottoman Empire", S, "the Ottoman Empire", N),
    ("in Pages, make a summary of mitosis", S, "mitosis", P),
    ("open TextEdit and write an overview of Norse mythology", S, "Norse mythology", T),
    ("generate a short summary of CRISPR in Microsoft Word with sources", S, "CRISPR", W),
    ("make me a Word summary of the Panama Canal", S, "the Panama Canal", W),
    ("do a summary of the Inception movie in Word for me", S, "the Inception movie", W),
    ("can you uh make a summary of like the Amazon rainforest in a word doc", S, "the Amazon rainforest", W),
    ("write me a summary of bitcoin and put it in Word", S, "bitcoin", W),
]

NO = [
    "give me a summary of black holes", "tell me the overview of machine learning",
    "summarize black holes in Word", "what is a report", "how do I write a report on sleep",
    "write a research report on sleep", "write a research paper on sleep in Word", "write an essay about sleep",
    "write a paper on sleep", "do some research on sleep and give me a summary in Word",
    "write a report on this page", "write a report about this video", "make a report on this article",
    "write a summary of this page in Word", "make a summary of the video in a document", "give me a summary of this video in Notes",
    "write a summary of the article in Word", "make a summary of this tab in a doc", "write a summary of the email in Word",
    "write a summary of the email from Sam in Word", "make a summary of the file in a document", "write a summary of the document in Word",
    "write a summary of the meeting in Word", "make a summary of the last team meeting in a doc", "write a summary of today's meeting in Word",
    "make a summary of the chat in Notes", "write a report on the screen", "write a report on what's on my screen",
    "write a summary of what is on the screen in Word", "make a report on my sales", "write a report about my summer vacation",
    "write a summary of my notes in Word", "write a report on our quarterly sales", "write a report on it", "make a report about that",
    "write a summary of them in a doc", "write a report on these", "write a report about him", "make a summary of everything on this page in Word",
    "write a summary of the text in a document", "make a summary of the homework in Word", "write a report on the exam",
    "write a summary of chapter 3 in Word", "write a summary of the book I just read in Word", "write a report on what we talked about",
    "write a summary of the conversation in Notes", "do a book report on this", "write a book report on Holes",
    "report back", "report back to me on the prices", "report a bug", "report an issue", "report a problem", "report spam",
    "report this video", "report him", "write a bug report about the crash", "write a report about a bug in the app",
    "give me the weather report", "what's the weather report for Boston", "give me a traffic report for the highway",
    "get my credit report", "I need a credit report on Sam", "write an expense report for my trip", "write a lab report on osmosis",
    "open my report", "find the report on sleep", "read the report about inflation", "send my report to Sam", "print the report",
    "share the report on sales", "open the report that Sam sent", "find the report that I wrote about dogs", "show me a report on dogs",
    "the report that I need is due", "open the summary document", "make the report shorter", "add a summary to this document",
    "write my report on sleep", "take notes on this video", "take notes about black holes in Word", "make notes on sleep",
    "write a report on sleep and send it to Sam", "write a report on sleep and email it to my boss",
    "write a report on sleep, then send it", "write a summary of sleep in Word and text it to Mom", "write a report on sleep and print it",
    "email me a report on sleep", "write a report on sleep then open Safari", "write a report on sleep. Also set a timer.",
    "write a report on cats with a photo of each breed and the price", "make a Word document of all Lego sets with photos and prices and a summary",
    "find all Netflix approved cameras", "tell Sam to write a report on sleep", "remind me to write a report on sleep",
    "search for reports on sleep", "find a summary of black holes online", "download the annual report", "write a report",
    "make a summary in Word", "write a report in Word", "do the report", "create a bug report", "Report a Bug",
    "give me a brief overview of the video transcript", "Render a succinct summary of the quarterly findings.",
    "research electric cars on several websites and give me a summary", "make a report card", "write a report card comment for Sam",
    "", "report", "summary",
]


@pytest.mark.parametrize("said,kind,subject,into", YES)
def test_read(said, kind, subject, into):
    assert report_ask(said) == ReportAsk(kind, subject, into)


@pytest.mark.parametrize("said", NO)
def test_not_read(said):
    assert report_ask(said) is None


# The only earlier wordings that are read here: two reports that are not about websites, two outlines that are not papers,
# and white papers, which are reports now.
# Since "write a summary of X" is a document (the owner: what is typed up goes into Word), these are read too:
REPORTS = {
    "Write a report on the best local AI models.", "write a report on black holes in Word",  # look-alikes of "use local AI", and reports
    "I need a brief outline of the second chapter.",  # said beside "next chapter" of a video, and an outline all the same
    "Write a summary of Stoicism", "Write a brief on genetics", "Draft a summary of the latest economic trends",
    "write a brief overview of the lifecycle of a star", "write a summary of the plot of the great gatsby",
    "Would you be able to write a brief summary of the current trends in renewable energy?",
    "could you, uh, like write a little summary about, um, the life of Marie Curie?",
    "Could you research tennis elbow and type it up in Word?", "I need you to research black holes and type everything up in Word.", "Research inflation and write a summary into a Word document for me.",
    "Research volcanoes and type it up in Word",
    "create an outline for a presentation on renewable energy", "make an outline for a presentation on artificial intelligence",
    "Produce a detailed white paper on headphone noise isolation for my upcoming presentation.",
    "Write an in-depth white paper about the conservation of coral reefs as a foundational text for my project.",
    "Write a complete white paper on the iPhone 18 Pro Max because I need a deep dive into its hardware.",
    "Compose a comprehensive white paper on electric vehicle adoption as I am working on a report.",
    "Prepare a report on inflation", "Could you write a detailed report on the cultural significance of the Renaissance?"}


def test_earlier_wordings_are_not_read():
    said = []
    for f in sorted((Path(__file__).parent / "data").iterdir()):
        if f.name in ("doc_wordings_dec27.jsonl", "any_words_dec28.jsonl", "page_wordings_dec29.jsonl"):
            continue  # these are asks for documents
        for line in f.read_text(encoding="utf-8").splitlines():
            if f.suffix == ".jsonl" and line.strip():
                said += [v for v in json.loads(line).values() if isinstance(v, str)]
            elif f.suffix == ".txt":
                said += line.lstrip("=!@ ").split("|")
    assert {s for s in said if report_ask(s)} == REPORTS


@pytest.mark.parametrize(
    "said",
    ["write a report on " + ", " * 240, "write a report on " + "a " * 240, "write a report " + "short " * 75, "write a report on " + "for school " * 43,
     "write a report " + "with pictures " * 33 + "x", "write a report " + " " * 460 + "x", "write a report on x " + "in word " * 58, "summary " * 62,
     "write a report on x " + "and then " * 52, "write a report on " + "1 page " * 68, "make a doc with " * 30 + "a summary",
     "write a report " + "for my " * 68, "write a report on x " + "2 pages, " * 52, "can you " * 55 + "write a report on x"],
)
def test_quick(said):
    start = time.perf_counter()
    for _ in range(20):
        report_ask(said[:500])
    assert (time.perf_counter() - start) / 20 < 0.005


# ---------------------------------------------------------------- the owner's words for each kind (27 December)
PLAIN = [("report", R), ("briefing", R), ("write-up", R), ("white paper", R), ("whitepaper", R), ("case study", R), ("outline", "outline"), ("assessment", "review"), ("evaluation", "review"), ("critique", "review")]
EVERYDAY = [(w, R) for w in ["account", "analysis", "in-depth look", "deep dive", "breakdown"]] + [(w, "review") for w in ["review", "appraisal"]] + [
    (w, S) for w in ["summary", "overview", "synopsis", "recap", "abstract", "digest", "rundown", "brief", "summarization", "cheat sheet", "fact sheet", "quick guide", "primer"]
]


def _a(word: str) -> str:
    return f"an {word}" if word[0] in "aeio" else f"a {word}"


@pytest.mark.parametrize("word,kind", PLAIN)
def test_plain_words(word, kind):
    assert report_ask(f"write {_a(word)} on tidal power") == ReportAsk(kind, "tidal power")


@pytest.mark.parametrize("word,kind", EVERYDAY)
def test_everyday_words(word, kind):
    on = f"{'of' if word == 'account' else 'on'} tidal power"
    assert report_ask(f"give me {_a(word)} {on}") is None  # told, not written
    assert report_ask(f"make {_a(word)} {on}") == ReportAsk(kind, "tidal power")
    assert report_ask(f"give me {_a(word)} {on} in a Google Doc") == ReportAsk(kind, "tidal power", G)


WORDS = [
    ("I need a one-pager on heat pumps", S, "heat pumps", ""),
    ("make a 1 pager about lithium", S, "lithium", ""),
    ("make me the key points of the Treaty of Versailles in a doc", S, "the Treaty of Versailles", ""),
    ("write the main points about inflation in Notes", S, "inflation", N),
    ("make a cheat sheet for Python in Word", S, "Python", W),
    ("write a primer to options trading in Pages", S, "options trading", P),
    ("write a quick guide to composting in Word", S, "composting", W),
    ("do a deep dive into the Mars rovers in a Google Doc", R, "the Mars rovers", G),
    ("write an in-depth look at nuclear fusion as a document", R, "nuclear fusion", ""),
    ("make me a Word document with a deep dive on sharks", R, "sharks", W),
    ("write findings on tidal power in Word", R, "tidal power", W),
    ("write a status report on the Artemis program", R, "the Artemis program", ""),
    ("make a comparison report on Windows and Linux", R, "Windows and Linux", ""),
    ("write an account of the Battle of Hastings in Word", R, "the Battle of Hastings", W),
    ("make a black holes report", R, "black holes", ""),
    ("write me a black holes summary in Word", S, "black holes", W),
    ("make me an Apollo 11 report", R, "Apollo 11", ""),
    ("create a French Revolution briefing in Pages", R, "French Revolution", P),
    ("make a climate change one-pager", S, "climate change", ""),
    ("write a short honey bee overview as a doc", S, "honey bee", ""),
    ("make me a Word black holes report please", R, "black holes", W),
    ("give me a summary of black holes in Word, two sentences", S, "black holes", W),
    ("write a report on tigers in 500 words", R, "tigers", ""),
    ("write a report on tigers, about 300 words", R, "tigers", ""),
    ("write a report on tigers, two pages long", R, "tigers", ""),
    ("write a summary of tigers in three paragraphs in a doc", S, "tigers", ""),
    ("write a report on the meaning of one word", R, "the meaning of one word", ""),
    ("Produce a detailed white paper on headphone noise isolation for my upcoming presentation.", R, "headphone noise isolation", ""),
    ("Compose a comprehensive white paper on electric vehicle adoption as I am working on a report.", R, "electric vehicle adoption", ""),
    ("write a report on the end of the world as we know it", R, "the end of the world as we know it", ""),
]

WORDS_NOT = [
    "create an account on Netflix", "create an account on Google Docs", "create an account for Sam in Word", "make an account with Spotify",
    "open an account on Amazon", "write a review for this restaurant", "write a review for the restaurant in Notes", "leave a review on Amazon",
    "write a review on Amazon in Word", "review this", "review my essay", "write a review of this product in a doc", "write a review of the hotel in Word",
    "do an analysis of this spreadsheet", "do an analysis of the spreadsheet in Word", "make an analysis of the data in a doc", "analyze this",
    "brief me", "brief me on black holes", "study for my exam", "make a study plan", "make a study guide on biology in Word", "make a study playlist",
    "give me a recap of the game", "give me a recap of the game in a doc", "make a recap of my day in Notes", "write a recap of the meeting in Word",
    "write a recap of the episode in a doc", "make a recap of last night's game in Word", "outline of my essay", "make an outline of my essay in Word",
    "write an outline for my research paper in Word", "write a thesis statement about dogs", "write a thesis statement on dogs in Word",
    "read a journal article about sleep", "find a journal article on sleep", "open the journal article about sleep", "summarize a journal article",
    "write an abstract for my paper", "write an abstract for my paper in Word", "what are the findings of the study", "the findings of the report",
    "read me the findings on sleep", "review my resume in Word", "outline the steps", "what are the key points", "give me the key points of this video",
    "write the main points of this page in a doc", "give me a rundown", "give me a brief overview of black holes",
    "make a sales report", "make the report", "make a weather summary in Word", "make a bug report",
    "write an expense summary in Word", "make my black holes report", "make this black holes report longer", "make a video summary in a doc",
    "make a black holes report and send it to Sam", "write a meeting summary in Word", "open the black holes report", "find a black holes summary in Word",
    "make a Word summary", "write a one page report", "make a report card", "get a case study from the drive",
]


@pytest.mark.parametrize("said,kind,subject,into", WORDS)
def test_words(said, kind, subject, into):
    assert report_ask(said) == ReportAsk(kind, subject, into)


@pytest.mark.parametrize("said", WORDS_NOT)
def test_words_not(said):
    assert report_ask(said) is None


# Other names for a paper (research_asks.py).
PAPERS = [
    ("write a journal article on sleep", "sleep", ""),
    ("write a scholarly article about coral reefs in Word", "coral reefs", W),
    ("write an academic article on inflation", "inflation", ""),
    ("write an academic paper on space tourism", "space tourism", ""),
    ("write a scholarly essay on Stoicism", "Stoicism", ""),
    ("do a term paper on bees", "bees", ""),
    ("write a scientific paper about CRISPR", "CRISPR", ""),
    ("write a research article on vaccines", "vaccines", ""),
    ("write a literature review on microplastics", "microplastics", ""),
    ("do a literature review on sleep in a Google Doc", "sleep", G),
    ("write a dissertation on the Roman Empire", "the Roman Empire", ""),
    ("write a thesis on jazz", "jazz", ""),
    ("make a monograph about honey bees", "honey bees", ""),
    ("compose a treatise on free will in Pages", "free will", P),
    ("write a study on remote work in Word", "remote work", W),
    ("write a manuscript about glaciers as a document", "glaciers", ""),
    ("write a journal article on sleep using several websites", "sleep", ""),
    ("write a thesis on jazz, 20 pages", "jazz", ""),
    ("um can you write a literature review on tigers for my class", "tigers", ""),
]

NOT_PAPERS = [
    "write a thesis statement about dogs", "study for my exam", "make a study plan on biology", "do a study on sleep", "write a manuscript about glaciers",
    "read a journal article about sleep", "find a journal article on sleep", "get me a journal article on sleep", "open my dissertation",
    "summarize this journal article", "what is a literature review", "how do I write a thesis on jazz", "write a thesis on jazz and send it to Sam",
    "write an abstract for my thesis", "make an outline of my dissertation", "proofread my thesis", "print the monograph", "write a case study on Netflix",
    "write a study guide on cells in Word", "do a bible study on John in a doc",
]


@pytest.mark.parametrize("said,subject,into", PAPERS)
def test_papers(said, subject, into):
    found = asks(said)
    assert (found.kind, found.subject, found.into) == ("paper", subject, into)
    assert report_ask(said) is None


@pytest.mark.parametrize("said", NOT_PAPERS)
def test_not_papers(said):
    found = asks(said)
    assert found is None or found.kind != "paper"


@pytest.mark.parametrize("said", ["write a white paper on tidal power", "write a detailed white paper about bees", "write a white paper with sources on bees"])
def test_a_white_paper_is_a_report(said):
    assert asks(said) is None and report_ask(said).kind == R


@pytest.mark.parametrize(
    "said",
    ["make a " + "black " * 80 + "report", "write a thesis " + "on " * 160, "write a thesis on " + "1 page " * 68, "write a study " + "for my " * 68,
     "write a journal article on " + ", " * 240, "write a report on x " + "as I " * 92, "write a report on x " + "about 2 words " * 32, "make a " + "very " * 90 + "x report"],
)
def test_words_quick(said):
    start = time.perf_counter()
    for _ in range(20):
        report_ask(said[:500])
        asks(said[:500])
    assert (time.perf_counter() - start) / 20 < 0.01


# -------------------------------------------------------------- outlines and reviews
O, V = "outline", "review"
OUTLINES_AND_REVIEWS = [
    ("make an outline on the causes of World War I", O, "the causes of World War I", ""),
    ("write an outline about photosynthesis", O, "photosynthesis", ""),
    ("create a detailed outline of the French Revolution in Word", O, "the French Revolution", W),
    ("write an outline for an essay on school uniforms", O, "school uniforms", ""),
    ("make an outline of an essay about free speech in a Google Doc", O, "free speech", G),
    ("write a skeleton of a talk on climate change", O, "climate change", ""),
    ("make a structure for a 10 minute talk about bees", O, "bees", ""),
    ("write an outline for a research paper on frogs", O, "frogs", ""),
    ("write a critique of utilitarianism", V, "utilitarianism", ""),
    ("write an assessment of nuclear power", V, "nuclear power", ""),
    ("do an assessment on the Cold War", V, "the Cold War", ""),
    ("write an evaluation of the Common Core standards in Pages", V, "the Common Core standards", P),
    ("write a review of Dune in Word", V, "Dune", W),
    ("make a review of the Sony WH-1000XM6 as a document", V, "the Sony WH-1000XM6", ""),
    ("write an appraisal of Picasso's blue period in a doc", V, "Picasso's blue period", ""),
    ("write the pros and cons of electric cars in Word", V, "electric cars", W),
    ("make a pros and cons list of remote work in a Google Doc", V, "remote work", G),
    ("make a Word document with the strengths and weaknesses of solar power", V, "solar power", W),
    ("write a literature review on sleep", "", "", ""),
]

NOT_OUTLINES_OR_REVIEWS = [
    "outline this", "outline the text", "make an outline of my essay", "draw an outline", "draw an outline of a cat", "make an outline of a cat",
    "make an outline of the text in Word", "make an outline of the cells", "add an outline to the shape", "make the outline thicker",
    "write an outline of this page", "outline of my essay", "make an outline", "what is the skeleton of a talk", "show me the structure of an atom",
    "make a skeleton of a cat", "give me the pros and cons of electric cars", "what are the strengths and weaknesses of solar power",
    "write a review on Amazon in Word", "write a review on Yelp", "write a review of the blender on Amazon in Word",
    "write a review on the App Store in Notes", "write a review for this restaurant", "leave a review", "write a performance review",
    "write a performance review for Sam in Word", "write an evaluation of my essay", "write a critique of this", "review that",
    "write a performance evaluation", "do a code review", "write an assessment of my work", "open the review", "read the evaluation of the school",
]


@pytest.mark.parametrize("said,kind,subject,into", OUTLINES_AND_REVIEWS)
def test_outlines_and_reviews(said, kind, subject, into):
    assert report_ask(said) == (ReportAsk(kind, subject, into) if kind else None)


@pytest.mark.parametrize("said", NOT_OUTLINES_OR_REVIEWS)
def test_not_outlines_or_reviews(said):
    assert report_ask(said) is None


@pytest.mark.parametrize("said", ["make an outline " + "of a talk " * 45, "write a skeleton of a " + "long " * 90, "write a review on " + "on amazon " * 46])
def test_outline_quick(said):
    start = time.perf_counter()
    for _ in range(20):
        report_ask(said[:500])
    assert (time.perf_counter() - start) / 20 < 0.005
