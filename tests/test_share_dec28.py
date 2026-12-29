"""28 December 2026, the owner: "Maybe it can't do shares to messages either? (send this video to ___ through
messages)". Sharing the page in front: the rules, the address, and the message through the real gate to a made-up
Messages. Nothing here sends anything."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import brain_host
import pytest

from tantis import sharing
from tantis.brain import share
from tantis.providers.fake import FakeProvider
from test_dec20_evening import button
from test_server import ack, client, send

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def got(said):
    return sharing.asked(said)


@pytest.mark.parametrize(
    ("said", "who"),
    [("send this video to Nora", "Nora"), ("Share this with Nora through messages.", "Nora"), ("text this link to Jordan", "Jordan"),
     ("send Nora this page", "Nora"), ("Send Nora this article, please", "Nora"), ("send Nora this video on iMessage", "Nora"),
     ("Can you send this video to my mom?", "Mom"), ("send my dad the link to this page", "Dad"), ("shoot this over to Casey", "Casey"),
     ("send Jordan Reed this video", "Jordan Reed"), ("send this to the Jordan and Casey group chat", "Jordan and Casey"),
     ("send a message to Nora with this link", "Nora"), ("text this to nora", "Nora"), ("Tantis, message Casey the link", "Casey"),
     ("forward this article to Nora", "Nora"), ("open Messages and send Nora this link", "Nora"), ("use messages to share this recipe with Casey", "Casey"),
     ("send what I'm watching to Nora", "Nora")],
)  # fmt: skip
def test_a_message_is_asked_for(said, who):
    s = got(said)
    assert s is not None and (s.how, s.who, s.time) == ("messages", who, False)


@pytest.mark.parametrize(
    "said",
    ["send this to the printer", "send this to Safari", "open this in Zen", "send this page to my phone", "send this file to Nora",
     "text Nora that this video is great", "send this window to the left", "Send this page to the other display.", "send it to the other screen",
     "send this to Nora on WhatsApp", "share this to Reddit", "share this on Twitter", "send Nora a message", "send Nora the video of the dog",
     "send this screenshot to Nora", "send this document to Nora", "send Nora the summary", "send this email to Nora", "drop this on the desktop",
     "send this to him", "share this with everyone", "send this to my class", "share my screen with Nora", "send this to nora", "send Nora this video and then close the tab",
     "text Nora about this video", "tell Nora this video is funny", "send the link from my last mail to Nora", "did Nora send this video", "send this to Word",
     "send this to the group", "send this tab to a new window", "send Nora five dollars", "send this video to Nora tomorrow at 5"],
)  # fmt: skip
def test_look_alikes_are_left_alone(said):
    assert got(said) is None


@pytest.mark.parametrize(
    "said",
    ["copy the link of this video", "copy the link", "copy this link", "Copy the URL of this page.", "copy this video's link",
     "copy the video link", "grab the link to this", "can you copy the link to my clipboard", "put the link to this video on my clipboard"],
)  # fmt: skip
def test_copy_the_link(said):
    s = got(said)
    assert s is not None and s.how == "copy" and not s.time


@pytest.mark.parametrize("said", ["copy this", "copy that", "copy the first link", "copy the link under my pointer", "copy the selected text", "copy this video", "open the link", "copy the link and send it to Nora"])
def test_not_a_copy_of_the_address(said):
    s = got(said)
    assert s is None or s.how != "copy"


@pytest.mark.parametrize("said", ["copy the link at this time", "copy the video link at the current time", "send this video to Nora from here", "send Nora this video at this timestamp", "text Nora a link to this video starting at this point", "copy the link with the timestamp"])
def test_at_the_time_it_is(said):
    assert got(said).time


def test_mail_and_words_said_with_it():
    assert (got("email this to Nora").how, got("send this video to Nora by email").how, got("mail Nora this article").how) == ("mail", "mail", "mail")
    assert got("send this video to Nora and say you have to watch this").words == "you have to watch this"
    assert got("send it to Nora").it and not got("send this to Nora").it


@pytest.mark.parametrize(
    ("address", "seconds", "out"),
    [
        (VIDEO + "&list=RD123&start_radio=1&pp=ygUE&t=44s", None, VIDEO),
        ("https://youtu.be/dQw4w9WgXcQ?si=abc", 70, VIDEO + "&t=70s"),
        ("https://m.youtube.com/watch?app=desktop&v=dQw4w9WgXcQ", None, VIDEO),
        ("https://www.youtube.com/shorts/abcDEF12345?feature=share", None, "https://www.youtube.com/shorts/abcDEF12345"),
        ("https://example.com/a?utm_source=x&id=5&fbclid=1#part", None, "https://example.com/a?id=5#part"),
        ("https://example.com/s?q=a+b%20c", None, "https://example.com/s?q=a+b%20c"),
        ("file:///tmp/a.pdf", None, ""),
        ("about:blank", None, ""),
    ],
)
def test_the_address_passed_on(address, seconds, out):
    assert sharing.clean(address, seconds) == out


# ------------------------------------------------------------ the message, through the real gate
def results(name):
    out = [dict(role="AXStaticText", value="Conversations", x=20, y=10, w=20, h=3, layer="popover")]
    return out + [dict(role="AXStaticText", value=v, x=20, y=20 + 4 * i, w=20, h=3, layer="popover") for i, v in enumerate([name, f"Messages with: {name}"])]


class Mac:
    """Messages as the steps see it: the search, the conversation's title, the message field."""

    def __init__(self, person="Nora Lind", opens=None):
        self.person, self.opens, self.front, self.lines = person, opens or person, "Zen", []
        self.typed, self.clicked_search, self.title, self.searched = "", False, "Casey Cole", ""

    def controls(self):
        out = [button("", 5, 2, 20, 4, role="AXTextField", placeholder="Search", value=self.searched),
               button("", 50, 85, 30, 6, role="AXTextField", label="Message", placeholder="iMessage", value=self.typed)]  # fmt: skip
        return out + (results(self.person) if self.searched and self.title != self.opens else [])

    def run(self, line):
        self.lines.append(line)
        if line.startswith("open "):
            self.front = "Messages"
        elif line.startswith("click "):
            x, y = (int(v) for v in line.split()[1:3])  # the client gets pixels of a frame of 100 by 100
            if y < 15:
                self.clicked_search = True
            elif y < 80:
                self.title = self.opens
        elif line.startswith("type "):
            text = json.loads(line[5:])
            if self.clicked_search and not self.searched:
                self.searched = text
            else:
                self.typed += text


def go(monkeypatch, said, mac, *, approve=True, confirmations=True, address=VIDEO + "&list=RD1&pp=x", front="Zen", history=()):
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr("tantis.server.session.get_provider", lambda *_: FakeProvider())
    asked, errors, says = [], [], []

    async def run():
        async with client("drive", drive_consent=True, capabilities=["ax.query"]) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"  # a scripted one only plays dry runs
            s.confirmations, s.platform = confirmations, "macos"
            s.FRONT_SETTLE_S = 0
            mac.front = front
            s.state["frontmost_app"] = front

            async def page_address():
                return address

            async def controls(_frame):
                return mac.controls()

            s.page_address, s.controls = page_address, controls
            s.ax_title = None
            monkeypatch.setattr(share, "to_clipboard", lambda text: mac.lines.append(f"clipboard {text}"))
            await send(ws, "input.text.append", text=said)
            async with asyncio.timeout(25):
                while True:
                    e = json.loads(await ws.recv())
                    kind, data = e["type"], e["data"]
                    if kind == "computer.commands":
                        for c in data["cmds"]:
                            mac.run(c["line"])
                            s.state["frontmost_app"], s.ax_title = mac.front, mac.title
                            await ack(ws, c)
                    elif kind == "confirm.request":
                        asked.append(data["summary"])
                        await send(ws, "confirm.reply", confirm_id=data["confirm_id"], approved=approve)
                    elif kind == "error":
                        errors.append(data["message"])
                    elif kind == "say":
                        says.append(data["text"])
                    elif kind == "computer.label.updated" and data["label"] == "Listening":
                        return s

    session = asyncio.run(run())
    return asked, errors, says, session


def test_the_link_goes_into_her_conversation_and_return_is_asked(monkeypatch):
    mac = Mac()
    asked, errors, _, _ = go(monkeypatch, "send this video to Nora", mac)
    assert errors == [] and mac.title == "Nora Lind" and mac.typed == VIDEO
    assert [x for x in mac.lines if x.startswith("press return")] == ["press return"]
    assert len(asked) == 1 and "return" in asked[0].lower(), asked


def test_no_to_the_question_sends_nothing(monkeypatch):
    mac = Mac()
    asked, errors, _, _ = go(monkeypatch, "send this video to Nora", mac, approve=False)
    assert asked and "press return" not in mac.lines and errors == []


def test_with_confirmations_off_nothing_asks(monkeypatch):
    mac = Mac()
    asked, errors, _, _ = go(monkeypatch, "text this link to Nora", mac, confirmations=False)
    assert asked == [] and errors == [] and "press return" in mac.lines


def test_another_conversation_gets_nothing(monkeypatch):
    """The click opened somebody else's: not a word is typed."""
    mac = Mac(opens="Mom, Dad & Nora")
    _, errors, says, _ = go(monkeypatch, "send this video to Nora", mac, confirmations=False)
    assert mac.typed == "" and "press return" not in mac.lines and "nothing" in (errors + says)[0]


def test_a_draft_of_the_users_is_not_sent_with_it(monkeypatch):
    mac = Mac()
    mac.typed = "see you at"
    _, errors, _, _ = go(monkeypatch, "send this video to Nora", mac, confirmations=False)
    assert "press return" not in mac.lines and errors


class Preview(Mac):
    """Messages draws a typed link as a preview: one attached thing stands where the address was."""

    drawn = staticmethod(lambda typed: typed.replace(VIDEO, "\ufffc"))

    def controls(self):
        typed, self.typed = self.typed, self.drawn(self.typed)
        out = super().controls()
        self.typed = typed
        return out


@pytest.mark.parametrize("said", ["send this video to Nora", "text Nora this link and say watch this one tonight it is really good and then tell me"])
def test_a_link_drawn_as_a_preview_is_still_sent(monkeypatch, said):
    mac = Preview()
    asked, errors, _, _ = go(monkeypatch, said, mac)
    assert errors == [] and asked and "press return" in mac.lines


@pytest.mark.parametrize("drawn", [
    lambda t: t.replace(VIDEO, "\ufffc\ufffc"),  # a second thing came along
    lambda t: "see you \ufffc" if t else "",  # other words than the ones typed
    lambda t: t.replace(VIDEO, ""),  # the address is gone and nothing stands for it
])  # fmt: skip
def test_anything_else_in_the_field_is_not_sent(monkeypatch, drawn):
    mac = Preview()
    mac.drawn = drawn
    _, errors, says, _ = go(monkeypatch, "send this video to Nora", mac, confirmations=False)
    assert "press return" not in mac.lines and (errors or says)


def test_something_attached_before_stops_it_before_a_word_is_typed(monkeypatch):
    mac = Mac()
    mac.typed = "\ufffc"  # a photo left in the field
    _, errors, says, _ = go(monkeypatch, "send this video to Nora", mac, confirmations=False)
    assert mac.typed == "\ufffc" and "press return" not in mac.lines and "attached" in (errors + says)[0]


def test_without_an_address_messages_is_not_touched(monkeypatch):
    mac = Mac()
    _, errors, _, _ = go(monkeypatch, "send this video to Nora", mac, address=None)
    assert mac.lines == [] and "address" in errors[0]


def test_the_link_is_copied(monkeypatch):
    mac = Mac()
    _, errors, says, _ = go(monkeypatch, "copy the link of this video", mac)
    assert mac.lines == [f"clipboard {VIDEO}"] and errors == [] and says == ["Link copied"]


def test_copy_the_link_at_this_time(monkeypatch):
    mac = Mac()
    # The bar says the old second until the pointer is over the video.
    mac.controls = lambda: [button("Seek slider", 5, 90, 90, 2, role="AXSlider", value=f"{72 if any(x.startswith('move') for x in mac.lines) else 2} of 213")]
    go(monkeypatch, "copy the link at this time", mac)
    assert mac.lines[0].startswith("move ") and mac.lines[1:] == [f"clipboard {VIDEO}&t=72s"]


def test_a_mail_is_written_by_the_model_with_the_whole_address():
    s, hints = Says(), []

    async def page_address():
        return VIDEO + "&list=RD1"

    s.page_address = page_address
    b = SimpleNamespace(hints=hints)
    assert share.wanted(s, "email this to Nora", "drive") is None
    asyncio.run(share.mail_hint(s, b, "email this video to Nora"))
    asyncio.run(share.mail_hint(s, b, "email Nora that I am late"))
    assert len(hints) == 1 and VIDEO in hints[0] and "list=" not in hints[0]


class Says:
    platform, local, capabilities, target_app, history = "macos", False, {"ax.query"}, None, []

    def __init__(self, front="Zen"):
        self.state = {"frontmost_app": front}


def test_only_a_page_in_a_browser_on_a_mac():
    assert share.wanted(Says(), "send this video to Nora", "drive")
    assert share.wanted(Says("Finder"), "send this to Nora", "drive") is None
    assert share.wanted(Says(), "send this to Nora", "guide") is None
    assert share.wanted(Says(), "send this to Nora", "background") is None
    assert share.wanted(Says(), "copy the link", "background")
    assert share.wanted(Says(), "copy the link at this time", "background") is None
    s = Says()
    s.history = [("write an essay", "done", True)]
    assert share.wanted(s, "send it to Nora", "drive") is None and share.wanted(s, "send this to Nora", "drive")


def test_the_wordings_of_the_local_model():
    """Written by gemma4:26b, 28 December; the ones that were read right are kept."""
    rows = [json.loads(line) for line in (Path(__file__).parent / "data" / "share_wordings_dec28.jsonl").read_text().splitlines()]
    assert len(rows) > 600
    for row in rows:
        s = got(row["said"])
        assert ("none" if s is None else "copytime" if s.how == "copy" and s.time else s.how) == row["want"], row["said"]


def test_when_the_user_takes_over_nothing_more_is_pressed(monkeypatch):
    mac = Mac()
    real, brains = mac.run, []
    make = share._brain

    def kept(*a):
        brains.append(make(*a))
        return brains[-1]

    def run(line):
        real(line)
        if line.startswith('type "https'):
            brains[0].interrupt("user input")  # they typed while the link was going in

    monkeypatch.setattr(share, "_brain", kept)
    mac.run = run
    _, errors, _, _ = go(monkeypatch, "send this video to Nora", mac, confirmations=False)
    assert "press return" not in mac.lines and errors


def test_this_over_a_mail_or_a_document_is_planned_as_before(monkeypatch):
    planned = []

    async def plan(self, b, t, *_a):
        planned.append(t.title)
        self.tasks.done(t.id)
        self.current = None
        await self.label("Listening")

    monkeypatch.setattr("tantis.server.session.Session.plan", plan)
    mac = Mac()
    go(monkeypatch, "send this to Nora", mac, address="https://mail.google.com/mail/u/0/#inbox/abc")
    assert planned == ["send this to Nora"] and mac.lines == []
    assert got("send this to Nora").vague and not got("send this link to Nora").vague
