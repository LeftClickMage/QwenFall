"""27 December: asked for a maker's watches with their names and prices, the
page was not read and the 4B made up both, with a note about being an AI."""

import asyncio

import pytest
from test_answers_dec20 import Browser

from tantis.brain import from_memory, steps

WATCHES = "Can you write me a summary of the ProMaster series of citizen watches? And I want a photo of each watch along with its name and price. In Word."
NOTE = "*(Note: As an AI, I cannot directly create or export files to your Word app. You can copy the text above and paste it into a Word document, or use an image generation tool to create the photos described.)*"
INVENTED = "The series has rugged watches.\n- The ProMaster X-300 (approx. $1,200) is a diver's watch.\n\n" + NOTE


def answered(monkeypatch, task, known, page="", titles="none"):
    """The research of `task` when the page says `page` and the model knows `known`."""
    asked = []

    async def ask(_provider, prompt, *a, **kw):
        asked.append(prompt)
        if prompt.startswith("The user asked"):
            return titles
        return known if "from what you know" in prompt else ""

    async def reads(*a, **kw):
        return page

    async def find(*a):
        return (200, 300)

    async def no_popup(*a, **kw):
        return False

    # products.py makes this document itself; here, the research path it came through.
    monkeypatch.setattr(steps, "product_ask", lambda _task: None)
    monkeypatch.setattr(steps, "_ask", ask)
    monkeypatch.setattr(steps, "answer_from_page", reads)
    monkeypatch.setattr(steps, "find", find)
    monkeypatch.setattr(steps, "covered_by_popup", no_popup)
    monkeypatch.setattr(steps, "blank_page", lambda *_: False)
    monkeypatch.setattr(steps, "same_page", lambda a, b, *_: a is b)
    return asyncio.run(Browser(task).go()), asked


def test_the_watches_are_not_made_up(monkeypatch):
    end, asked = answered(monkeypatch, WATCHES, INVENTED)
    assert "could not read it on the web" in end and "$" not in end and "X-300" not in end
    assert "As an AI" not in end and steps.KNOWN_NOTE not in end
    assert not [p for p in asked if "from what you know" in p]


def test_general_knowledge_is_still_answered_without_notes(monkeypatch):
    known = "A black hole is a place where gravity lets nothing out.\n- It forms when a large star collapses\n" + NOTE + "\nWould you like to know more?"
    end, _ = answered(monkeypatch, "Can you research what a black hole is and give me a summary?", known)
    assert "A black hole is a place" in end and "large star collapses" in end and steps.KNOWN_NOTE in end
    assert "As an AI" not in end and "Would you like" not in end and "image generation" not in end


@pytest.mark.parametrize(
    "task",
    [
        "How much is the Citizen Promaster diver?",
        "What models of the Citizen Promaster are there?",
        "Is the PlayStation in stock anywhere?",
        "What was the score of the Browns game?",
        "What are the opening hours of the public library?",
        "When is the next Apple event?",
        "What is the latest news about NASA?",
        "What is the newest version of Python?",
        "What is the address of the county museum?",
        "What is the phone number of the county museum?",
        "What are some good restaurants near me?",
        "Who is the president of France?",
    ],
)
def test_what_has_to_be_looked_up(task):
    assert from_memory.looked_up(task)


@pytest.mark.parametrize(
    "task",
    [
        "What is a black hole?",
        "Research about hamburgers and then give me a summary",
        "Who wrote Hamlet?",
        "How does an electric current flow?",
        "What is ambient occlusion?",
    ],
)
def test_general_knowledge_is_not_looked_up_only(task):
    assert not from_memory.looked_up(task)


@pytest.mark.parametrize(
    "fact",
    ["It costs $1,200.", "Get the BN0150-28E.", "Call (555) 123-4567.", "Use version 3.14.2.", "It opens at 9:30 AM.", "Go to 12 Main Street.", "It is in stock.", "About 900 euros."],
)
def test_such_a_fact_from_memory_is_not_given(monkeypatch, fact):
    end, _ = answered(monkeypatch, "Can you research about diving watches and then give me a summary?", f"Diving watches are tough.\n- {fact}")
    assert "could not read it on the web" in end and fact not in end


def test_what_was_read_or_said_by_the_user_is_no_invention():
    assert not from_memory.unread("The BN0150-28E costs $1,200.", "Citizen BN0150-28E, price $1200")
    assert not from_memory.unread("World War II ended in 1945, and water boils at 100 degrees.", "")


def test_facts_read_on_the_page_are_kept(monkeypatch):
    read = "The Promaster Dive BN0150-28E costs $375."
    end, _ = answered(monkeypatch, "Can you research the price of the Citizen Promaster diver?", INVENTED, page=read)
    assert read in end


def test_the_searchs_address_is_no_result(monkeypatch):
    """The model named the address bar as the best result, so no other website was tried."""
    link = dict(role="AXLink", title="Promaster watches - Citizen", url="https://www.citizenwatch.com/promaster", x=100, y=300, w=300, h=40)

    async def controls(self, frame):
        return [link]

    monkeypatch.setattr(Browser, "_controls_now", controls, raising=False)
    end, _ = answered(monkeypatch, WATCHES, "", titles="https://www.google.com/search?q=Citizen+ProMaster+series+watches")
    assert "Promaster watches - Citizen" in end and "google.com/search" not in end
