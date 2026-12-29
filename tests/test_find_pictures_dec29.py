"""29 December, 00:39, "Find me an image of a seal", with a chat in front: no rule took it, and the small model typed "seal image"
into the box of the chat and pressed Return."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from brain_host import as_brain_host
from test_brain import _live, _screen_moves_after_each_action
from test_small_models import DONE

from tantis.brain.lookup_asks import finds
from tantis.server.session import Session
from tantis.wordings import without_ums

TASK = "Find me an image of a seal."
SEAL = "https://www.google.com/search?q=seal&udm=2"


@pytest.mark.parametrize("browsing", [True, False])
@pytest.mark.parametrize("said, of", [(TASK, "seal"), ("can you find me some photos of red pandas", "red pandas"), ("find an image of a seal", "seal"), ("show me a picture of Saturn", "Saturn"), ("get me a seal image", "seal"), ("Show Saturn images", "Saturn"), ("show me what red pandas look like", "red pandas"), ("can I see a photo of Saturn", "Saturn"), ("show me what the Eiffel Tower looks like at night", "the Eiffel Tower at night"), ("find a night photo of the Eiffel Tower", "the Eiffel Tower night"), ("Would you please show me images of autumn forests?", "autumn forests")])
def test_pictures_are_found_on_the_web(said, of, browsing):
    assert finds(said, browsing) == ("pictures", of)


@pytest.mark.parametrize("said", ["find me a picture of my dog", "find photos of Mom", "find me a photo of us from the trip", "find the photo I took yesterday", "find me a picture of a seal and send it to Nora", "find me an image of a seal in Finder", "find me a photo in my downloads", "show me the wedding photos", "show all photos", "show me my latest photos", "show me what it looks like", "show me what the app looks like in dark mode", "show me the pictures on this page", "find a photo I took", "show me how to turn on picture in picture", "find me a web page with images"])
def test_ones_own_pictures_are_not(said):
    assert finds(said) is None


@pytest.mark.parametrize("front, there", [("Code", True), ("Zen", True), ("Photos", False), ("Finder", False)])
def test_with_photos_in_front_it_is_ones_own(front, there):
    s = SimpleNamespace(local=False, form_waits=lambda: False, target_app="", state={"frontmost_app": front})
    b = SimpleNamespace(provider=SimpleNamespace(brief=True), cfg=SimpleNamespace(guide=False, dry_run=False))
    found = Session.found_on_the_web(s, b, "find a picture of a seal")
    assert (found.text if found else None) == (SEAL if there else None)


def ran(monkeypatch, reply, task=TASK, front="Code", focus=None):
    as_brain_host(monkeypatch, "macos")
    brain, _, _, _ = _live([reply, DONE], early_done_threshold=None, verify_done=False, platform="macos")
    brain.provider.brief = True
    brain.frontmost_app, brain.resting_focus = lambda: front, lambda: focus
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run(task))
    return [c.raw for c in brain._ran if c.verb in ("open", "type", "press")]


TYPES = 'type "seal image"\npress return\n'
CHAT = {"role": "AXTextArea", "title": "Message input"}


@pytest.mark.parametrize("focus", [CHAT, {"role": "AXTextArea", "title": ""}, {"role": "AXTextField", "title": "iMessage chat"}, None])
def test_nothing_is_typed_into_a_chat(monkeypatch, focus):
    """The words open their search, and Return is not pressed."""
    assert ran(monkeypatch, TYPES, focus=focus) == [f'open "{SEAL}"']


@pytest.mark.parametrize(
    "task, front, focus",
    [
        ("find the seal image", "Notes", {"role": "AXSearchField", "title": "Search"}),
        ("find a seal image template", "Canva", {"role": "AXTextField", "title": "What do you want to make?"}),
        ("find the seal image layer", "Figma", None),
        ("write seal image in the chat", "Code", CHAT),
        ("find the seal image in Code", "Code", CHAT),
    ],
)
def test_what_is_meant_for_that_app_is_typed(monkeypatch, task, front, focus):
    assert ran(monkeypatch, TYPES, task, front, focus)[:1] == ['type "seal image"']


def test_show_me_a_thing_is_not_typed_into_an_unknown_field(monkeypatch):
    """Some apps do not say what has the keyboard."""
    typed = 'type "sourdough loaf"\npress return\n'
    assert ran(monkeypatch, typed, "show me a sourdough loaf") == ['open "https://www.google.com/search?q=sourdough+loaf"']
    assert ran(monkeypatch, typed, "show me a sourdough loaf", "Spotify")[:1] == ['type "sourdough loaf"']


def test_the_wordings_of_a_local_model():
    """By gemma4:26b, 29 December."""
    file = Path(__file__).parent / "data" / "picture_wordings_dec29.jsonl"
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    wrong = [r["said"] for r in rows if bool((found := finds(without_ums(r["said"]))) and found[0] == "pictures") != (r["want"] == "pictures")]
    assert len(rows) > 500 and not wrong
