"""29 December: "Use lookup. Show me a photo of a seal." took the small model 36 s and twelve steps in the browser. The owner: the
photo at the top right, in the bubble, is the middle ground."""

import asyncio
import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from tantis.brain import lookup_asks, pictures
from tantis.brain.lookup_asks import after_a_photo, for_the_bubble
from tantis.wordings import without_ums


@pytest.mark.parametrize(
    "said, found",
    [
        ("Use lookup. Show me a photo of a seal.", ("seal", 1, True)),
        ("use look up, show me a seal", ("a seal", 1, True)),
        ("Show me a photo of the iPhone.", ("the iPhone", 1, False)),
        ("Find me an image of a seal.", ("seal", 1, False)),
        ("show me photos of a seal", ("seal", 3, False)),
        ("show me five photos of red pandas", ("red pandas", 5, False)),
        ("What does a red panda look like?", ("red panda", 1, False)),
        ("what do capybaras look like", ("capybaras", 1, False)),
        ("what does the Eiffel Tower look like", ("the Eiffel Tower", 1, False)),
    ],
)
def test_into_the_bubble(said, found):
    got = for_the_bubble(said)
    assert got and got[1:] == found[1:] and got[0].removeprefix("a ") == found[0].removeprefix("a ")


@pytest.mark.parametrize(
    "said",
    ["look up a photo of a seal", "search for pictures of seals", "find me pictures of seals on Google", "show me ten pictures of cats", "show me photos of seals in my browser", "find me a picture of my dog", "what does it look like", "what does the button look like",
     "what does a good resume look like", "what does my essay look like", "use look up to find out how tall seals are", "show me how to turn on picture in picture", "use look up to find a video of a seal"],
)  # fmt: skip
def test_not_into_the_bubble(said):
    assert for_the_bubble(said) is None


def test_after_a_photo():
    assert after_a_photo("another one") == ("more", 1) and after_a_photo("Show me more.") == ("more", 3) and after_a_photo("open them in my browser") == ("page", 0)
    assert not any(map(after_a_photo, ["next", "more information", "show me the next slide", "open the browser", "another tab please now"]))


def figure(n, title="Harbor seal", site="example.org", size="1200 × 800", host="external-content.duckduckgo.com"):
    return (
        f'<li><figure><div><img src="https://{host}/iu/?u=https%3A%2F%2Fpics.example%2F{n}&amp;f=1" alt="{title}"><span>{size}</span></div>'
        f'<figcaption><a href="https://{site}/p{n}"><h3 title="{title}">{title}</h3><img src="https://external-content.duckduckgo.com/ip3/{site}.ico"></a></figcaption></figure></li>'
    )


def page(*figures):
    return "<html><body><ol>" + "".join(figures) + "</ol></body></html>"


def jpeg(color="gray"):
    out = BytesIO()
    Image.effect_noise((400, 300), 60).convert("RGB").save(out, "JPEG", quality=95)
    return out.getvalue()


def test_the_page_is_read():
    found = pictures.photos(page(figure(1), figure(1), figure(2, "A (nice) seal"), figure(3, host="evil.example")))
    assert [(p.page, p.width, p.height) for p in found] == [("https://example.org/p1", 1200, 800), ("https://example.org/p2", 1200, 800)]
    assert found[0].site == "example.org"


def test_the_best_comes_first():
    found = pictures.photos(page(figure(1, "Seal kit vector clipart"), figure(2, "Harbor seal", "www.alamy.com"), figure(3, "Harbor porpoise"), figure(4, "A harbor seal rests"), figure(5, "Harbor seal", size="120 × 90")))
    assert pictures.ranked(found, "harbor seal")[0].page.endswith("/p4")
    assert pictures.ranked(found, "seal clipart")[0].page.endswith("/p1")


def test_what_is_written_holds_no_foreign_markdown():
    p = pictures.Photo("Seal](https://evil.example) ![x", "https://external-content.duckduckgo.com/iu/?u=a(b)", "https://example.org/")
    text = pictures.written("Seal", [p])
    assert text.count("](") == 1 and "%28b%29" in text and text.startswith("Seal\n![")


@pytest.mark.parametrize("said, first", [("2, 1", 1), ("none", 0), ("", 0), ("9", 0)])
def test_the_model_picks(monkeypatch, said, first):
    async def ask(provider, prompt, frame, *a, **k):
        assert "a photo of a seal" in prompt and frame.width == 960
        return said

    monkeypatch.setattr(pictures, "_ask", ask)
    there = [(pictures.Photo(f"seal {i}", f"a{i}", f"https://example.org/{i}"), jpeg()) for i in range(4)]
    assert asyncio.run(pictures.picked(object(), "Show me a photo of a seal", "seal", there))[0] is there[first][0]


def test_a_robot_check_is_left_alone():
    async def source(url):
        return "<html><body>Unfortunately, bots use DuckDuckGo too.</body></html>", url

    assert asyncio.run(pictures.find("seal", source)) == ([], [])


def test_the_next_ones_are_from_the_same_page(monkeypatch):
    """ "Another one" after the model named one picture: the next eight of the page are looked at, no browser opens."""

    async def loads(client, photo):
        return b"" if photo.page.endswith("9") else b"x"

    async def picked(provider, asked, of, there):
        return [p for p, _ in there][:1]

    async def source(url):
        return page(*(figure(i) for i in range(1, 21))), url

    monkeypatch.setattr(pictures, "loads", loads)
    monkeypatch.setattr(pictures, "picked", picked)
    good, left = asyncio.run(pictures.find("seal", source))
    assert len(good) == 1 and len(left) == 12
    good, left = asyncio.run(pictures.checked(left, "seal"))
    assert [p.page[-3:] for p in good] == ["p10"] and len(left) == 4


def test_only_code_may_let_pictures_in():
    """The words of a model never carry the permission: `pictures` is said in one place."""
    said = [p for p in Path(pictures.__file__).parents[1].rglob("*.py") if "pictures=True" in p.read_text()]
    assert [p.name for p in said] == ["looking.py"]


def wanted(text, front="Zen", caps=("page.read", "pictures"), pictured=None, **more):
    from tantis.server.looking import Looking

    s = SimpleNamespace(can_look_up=lambda b: "page.read" in caps, capabilities=caps, stay_local=False, form_waits=lambda: False, pictured=pictured, clock=SimpleNamespace(now=lambda: 100.0), state={"frontmost_app": front}, **more)
    return Looking.photo_wanted(s, SimpleNamespace(), text)


def test_when_it_is_shown_there():
    from tantis.server.looking import Photos

    assert wanted("Show me a photo of a seal").of == "seal"
    assert wanted("Show me a photo of a seal", caps=("page.read",)) is None  # an app that cannot draw it
    assert wanted("Show me a photo of a seal", front="Photos") is None and wanted("use look up, show me a photo of a seal", front="Photos") is not None
    had = Photos("seal", "Show me a photo of a seal", [1, 2, 3, 4], 1)
    had.at = 90.0
    assert wanted("another one", pictured=had).rest == [1, 2, 3, 4] and "udm=2" in wanted("open them in my browser", pictured=had).text
    none_left = Photos("seal", "Show me a photo of a seal", [], 1)
    none_left.at = 90.0
    assert "udm=2" in wanted("another one", pictured=none_left).text  # the page of results has more
    none_left.left = [5, 6]
    assert wanted("another one", pictured=none_left).left == [5, 6]
    had.at = -500.0
    assert wanted("another one", pictured=had) is None


def test_the_wordings_of_a_local_model():
    """By gemma4:26b, 29 December."""
    file = Path(__file__).parent / "data" / "photo_wordings_dec29.jsonl"
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    wrong = [r["said"] for r in rows if (for_the_bubble(without_ums(r["said"])) is not None) != (r["want"] == "bubble")]
    assert len(rows) > 500 and not wrong
    assert lookup_asks.for_the_bubble("") is None
