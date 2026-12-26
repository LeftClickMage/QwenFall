""" "Research X" is Google's AI answer and websites, "use websites for X" only those, "a research paper on X" a whole paper (the owner,
26 December). The odd lines of each list were seen while the rule was written, the even ones only scored afterwards."""

import time

import pytest

from qwenfall.research_asks import Ask, asks

# kind | app | subject, @ for what is on the screen or was spoken of last | what is said
SAID = """
page||the new iPhone 18 Pro Max|research the new iPhone 18 Pro Max
page||the new iPhone 18 Pro Max|Can you research about the new iPhone 18 Pro Max?
page|Notes|the new iPhone 18 Pro Max|Research about the new iPhone 18 Pro Max and put it in a note.
page|Notes|the LARQ water bottle|Do some research about the LARQ water bottle. And put that research into a new note.
page||black holes|do some research on black holes for me
page||how bread rises|could you please research how bread rises
page||the French Revolution|I want you to research the French Revolution and give me a detailed summary
page||electric cars|do a bit of research into electric cars
page|Notes|solar panels|research solar panels and then write what you find in a new note
page|Word|tennis elbow|research tennis elbow and type it up in Word
page||poisonous frogs|Research about poisonous frogs and then give me a summary.
page||the best noise cancelling headphones|research the best noise cancelling headphones please
page||coral reefs|hey, research coral reefs in detail
page||the causes of World War I|I need you to do research on the causes of World War I
page||quantum computing|do a deep research on quantum computing
page||inflation|conduct some research about inflation and tell me what you find
page||@|research this topic
page||@|research this for me
page|Notes|@|do some research on this and put it in my notes
page||@|can you research that
page||@|research more about this topic
page||@|do more research on it please
page||salt and pepper|research salt and pepper
page||the history of YouTube|research the history of YouTube
page||what makes a hamburger healthy|research what makes a hamburger healthy
page||Tesla stock|go online and research Tesla stock
page||sourdough bread|go on the internet and do some research about sourdough bread
page||sleep|um, can you like research sleep
page|Notes|Marie Curie|open Notes and write some research on Marie Curie
page|Notes|the Roman Empire|in a new note, research the Roman Empire
page||the moon landing|research the moon landing online
page||vaccines|research vaccines on Google and summarize it
page||the James Webb telescope|I'd like you to research the James Webb telescope
page||how transistors work|please do research on how transistors work and explain it to me
page|Google Docs|climate change|research climate change and put it in a Google Doc
page|Pages|penguins|research penguins and write it up in Pages
page||the Great Depression|research the Great Depression for my history class
page||lithium batteries|I need some research on lithium batteries
page||Japan|start researching Japan
page||the Sony FX3|would you mind researching the Sony FX3
page||keto diets|research keto diets as thoroughly as you can
page||intermittent fasting|use AI to research intermittent fasting
page|Notes|heat pumps|research heat pumps, summarize everything, and save it to a new note
page|Notes|the Fly Cam Vista 2|can you do some research on the Fly Cam Vista 2 then make a new note with the information
page||nuclear fusion|let's do some research on nuclear fusion
page||why cats purr|research why cats purr
page||the difference between Rust and Go|research the difference between Rust and Go
page||Taylor Swift|give me some research on Taylor Swift
page||camera sensors|research camera sensors and write me a page about it
page|TextEdit|ocean currents|research ocean currents and put it in TextEdit
page||the pros and cons of nuclear power|look on the web and research the pros and cons of nuclear power
page||mechanical keyboards|research everything about mechanical keyboards
page||the new Tesla Model Y|do research for the new Tesla Model Y
page||gut bacteria|do a full research on gut bacteria, and make it detailed
page||photosynthesis|quickly research photosynthesis
page||Nvidia|research Nvidia and report back
page|Word|the Cold War|open Word and research the Cold War
page||black mold|research black mold, use the AI and some websites
page|Notes|the Eiffel Tower|research the Eiffel Tower and take notes
page||this year's election|research this year's election
sites||electric cars|research electric cars on several websites and give me a summary
sites||coral reefs|look at a few websites about coral reefs and summarize them
sites|Notes|camera apertures|Can you research about camera apertures, open up a few websites, read them, summarize it, and then put that into a new note?
sites||inflation|use websites to research inflation
sites||how vaccines work|Look up how vaccines work, use multiple sources
sites||sourdough bread|Research sourdough bread on three websites and give me a summary
sites||tennis elbow|go through several websites and find information on tennis elbow
sites||the moon landing|Research the moon landing with 5 different sources
sites||black holes|only use websites and research black holes
sites||heat pumps|research heat pumps using only websites
sites||the French Revolution|check multiple websites for information on the French Revolution
sites||electric cars|find a few sources about electric cars and summarize what they say
sites||penguins|research penguins, but just use websites
sites|Notes|solar panels|read a couple of articles about solar panels and put a summary in a new note
sites||what a black hole is|find out what a black hole is from different websites
sites||sleep|use some websites to find out about sleep
paper||photosynthesis|generate a research paper on photosynthesis
paper|Word|the French Revolution|generate a research paper on the French Revolution in Word
paper|Word|climate change|write a research paper about climate change in Microsoft Word
paper|Word|black holes|Write a research paper in Word on black holes.
paper||@|generate a research paper on this topic
paper|Word|@|can you generate a research paper on this in Word
paper||sleep deprivation|I need a research paper on sleep deprivation
paper||electric cars|make me a ten page research paper about electric cars
paper||the Great Depression|write a full research paper on the Great Depression for my history class
paper|Notes|coral reefs|write a research paper on coral reefs and put it in Notes
paper|Notes|Marie Curie|open Notes and type up a research paper about Marie Curie
paper|Word|the ethics of cloning|in Word, write me a research paper on the ethics of cloning
paper|Google Docs|video games and violence|create a research paper on video games and violence in Google Docs
paper|Pages|the Roman Empire|draft a research paper on the Roman Empire in Pages
paper||social media and mental health|please write a detailed research paper on social media and mental health
paper||quantum computing|could you put together a research paper about quantum computing
paper||nuclear energy|write a 2000 word research paper on nuclear energy
paper||the history of jazz|go all out and write a research paper on the history of jazz
paper||vaccines|write a research paper with sources about vaccines
paper||microplastics|write a research paper in APA format on microplastics
paper||deforestation|I want a full-on research paper about deforestation
paper||bees|do a research paper on bees
paper||lithium batteries|help me write a research paper on lithium batteries
paper||@|turn this into a research paper
paper||@|write a research paper about it
paper|Word|artificial intelligence|write a five page academic research paper on artificial intelligence and type it up in Word
paper|Word|obesity|generate a research paper on obesity as a Word document
paper||the James Webb telescope|give me a research paper on the James Webb telescope
paper||the minimum wage|compose a research paper regarding the minimum wage
paper||gene editing|can you do a term paper on gene editing
paper|Word|renewable energy|open Word and generate a research paper on renewable energy
paper||the opioid crisis|make a really long research paper on the opioid crisis with citations
paper||tennis elbow|write a research paper on tennis elbow using several websites
paper||why cats purr|write a research paper on why cats purr
paper|TextEdit|penguins|write a research paper on penguins in TextEdit
paper||zoos|generate me an entire research paper on zoos please
paper||@|make a research paper out of this
paper||the Silk Road|produce a well written research paper covering the Silk Road
paper|Word|dark matter|research dark matter and write a research paper on it in Word
paper||space tourism|write an academic paper on space tourism
""".strip().splitlines()

OTHER = """
search up the new iPhone 18 Pro Max
google black holes
look up the weather in Paris
search for coral reefs
do some research on YouTube
research transistors on YouTube
open my research paper
open the research folder
summarize this research paper
what is a research paper
find research papers on black holes
find me a research paper about sleep
search for research papers on climate change
type research frogs in the box
type "research black holes" in the search bar
apply for the research assistant job
what does a research assistant do
how do I research a company
how do you write a research paper
what is research
where is my research paper
close the research paper
save my research paper as a PDF
print the research paper
read the research paper out loud
stop researching
stop the research
cancel the research
don't research that
open the last research note
scroll down to the research section
click on Research
click the research tab
go to the research page
tell Sam I finished my research paper
email my professor about the research paper
text Anna that I am doing research on frogs
send my research to Sam
research electric cars and send it to Sam
research frogs and email it to my teacher
remind me to do research on black holes
add research to my calendar tomorrow
play a research podcast
play some music while I research
write an outline for my research paper
write a research paper outline on frogs
write a title for my research paper
write an introduction for my research paper about frogs
write a research proposal on frogs
write a conclusion for this research paper
fix the grammar in my research paper
proofread the research paper
continue writing my research paper
finish the research paper in Word
add a paragraph to my research paper
rename the file to research paper
create a folder called research paper
make a new folder named research
move the research paper to the desktop
write an email about my research paper
write a note that says research black holes
make a note to research black holes
translate this research paper to Spanish
how long should a research paper be
is this research paper any good
show me the research on this page
what does the research say about coffee
what did my research find
who wrote this research paper
download the research paper
open Word
open Notes and make a new note
open a few websites
close the other websites
what are some good websites to learn piano
open my websites
how many websites are open
summarize this page
summarize this website
summarize this video
write an essay about frogs
write a poem about research
write a paragraph about black holes
paper plane
write a letter to the research team
buy research paper binders
search Amazon for paper
research papers
research paper
my research
research
do research
the research paper is in Word
I finished my research paper
I'm writing a research paper on frogs, what should the title be
I am doing research on sleep, open Spotify
open Google Scholar
open the Cornell research website
find a research internship
find research labs in Boston
fill in the research experience question
what research experience do you have
switch to the research window
open a new window for research
put this video in picture in picture so I can research
open a separate window to research this topic
bring the research paper window forward
zoom in on the research paper
highlight the word research
copy the research paper title
select the research paper
insert a page break in my research paper
change the font of the research paper to Times
rate my research paper
check my research paper for plagiarism
cite this website
find a few YouTube videos about frogs
answer the question about research methods
scroll down a few pages
compare these websites
read this article
type up my research paper from the photo
share the research paper with Sam
""".strip().splitlines()

# Written after the rule was done with the lists above: 21 of 31 and 29 of 30 were right at first.
LATER = """
page||the Bermuda Triangle|yo do me some research on the Bermuda Triangle
page|Notes|the Switch 2|look, just research the Switch 2 and stick it in a note
page||volcanoes in Iceland|I'd love some research about volcanoes in Iceland
page||how to grow tomatoes indoors|research how to grow tomatoes indoors and give me all the details
page|Word|the Mongol Empire|do extensive research on the Mongol Empire and write it in a Word document
page||@|research what's on my screen
page||@|okay now research that for me please
page||F1 engines|can we research F1 engines
page||Stripe and Square|research Stripe and Square and compare them
page||the DJI Mini 5 Pro, how much it costs, and whether it's any good|research the DJI Mini 5 Pro, how much it costs, and whether it's any good
page|Notes|the Hoover Dam|make a note with research on the Hoover Dam
page||ADHD medication|research about ADHD medication, give me a really detailed page
page||octopus intelligence|do your research on octopus intelligence
page||mortgage rates|please go and research mortgage rates
page||the word serendipity|research the word serendipity
sites||mortgage rates|go to a few websites and tell me about mortgage rates
sites||octopus intelligence|I want you to use websites only to research octopus intelligence
sites||volcanoes in Iceland|look up volcanoes in Iceland but only from websites
sites|Word|the Hoover Dam|research the Hoover Dam on four websites and put it in Word
paper||the Bermuda Triangle|generate a research paper on the Bermuda Triangle please
paper|Word|octopus intelligence|I want you to generate a research paper about octopus intelligence and type it into Word
paper|Word|the Mongol Empire|Open up Microsoft Word and write a research paper on the Mongol Empire
paper||whether zoos are ethical|write me a research paper on whether zoos are ethical
paper||mortgage rates|generate a research paper. The topic is mortgage rates
paper||@|generate a research paper on this
paper||@|write a research paper
paper||the impact of AI on jobs|generate a big long research paper about the impact of AI on jobs
paper|Notes|the Hoover Dam|type me a research paper in my notes app about the Hoover Dam
paper|Word|ADHD medication|make a research paper for ADHD medication in Word
paper||lobsters|can you write up a research paper on lobsters with a bibliography
paper||Shakespeare's sonnets|write a seven page paper with research on Shakespeare's sonnets
""".strip().splitlines()

LATER_OTHER = """
show me research papers about lobsters
I need to finish my research paper tonight
where did I save the research on lobsters
put the research paper next to Safari
how is my research paper looking
research that my professor did
bookmark this research article
make the research paper full screen
write a caption for the research photo
what research has been done on lobsters
give me ideas for a research paper
give me a topic for a research paper
help me pick a research topic
write a summary of my research paper in Notes
open the research paper in Word
open research.google.com
turn the volume up on the research video
make this research paper shorter
pull up my research notes
create a reminder to write a research paper
delete the research paper
is there any research on lobsters
write a thesis statement for a research paper on lobsters
email Sam the research on lobsters
message my group that the research is done
read a book about research
who does research on lobsters
write a review of this research paper
add sources to my research paper
make a presentation about research
write a research paper on frogs and email it to Sam
research and development
research that my professor did
""".strip().splitlines()


def parsed(line):
    kind, app, subject, said = line.split("|")
    return Ask(kind, "" if subject == "@" else subject, app, app == "Notes", subject == "@"), said


@pytest.mark.parametrize("line", [*SAID, *LATER])
def test_what_is_asked_for(line):
    want, said = parsed(line)
    assert asks(said) == want


@pytest.mark.parametrize("said", [*OTHER, *LATER_OTHER])
def test_something_else(said):
    assert asks(said) is None


def test_the_saved_wordings():
    """What asked for several websites on 26 December still does, and nothing else in the saved lists is taken for research."""
    import json
    from pathlib import Path

    rows = [json.loads(line) for line in Path(__file__).with_name("data").joinpath("dec26_wordings.jsonl").read_text().splitlines()]
    kinds = [(r["want"], getattr(asks(r["said"]), "kind", None)) for r in rows]
    assert sum(k == ("several", "sites") for k in kinds) >= 250 and not [k for k in kinds if k[0] != "several" and k[1]]


def test_how_it_was_said():
    assert asks("Can you do some research for me? Look up best places to go in New Jersey, take the summary, and then put it into a notes app.") == Ask("page", "best places to go in New Jersey", "Notes", True)
    assert asks("Research and use websites. What makes a hamburger healthy?") == Ask("sites", "What makes a hamburger healthy")
    assert asks("research how to do a mail merge in Word") == Ask("page", "how to do a mail merge in Word")
    assert asks("research the iPhone 18, use AI and then websites to fact check") == Ask("page", "the iPhone 18")


def test_long_words_take_no_time():
    began = time.monotonic()
    for said in ("research " + "a " * 1500, "write a " + "very long " * 300 + "research paper", "research " + "and then the " * 250, "write a research paper " + "in Word on " * 270):
        asks(said)
    assert time.monotonic() - began < 0.5
