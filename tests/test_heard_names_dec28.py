"""28 December 2026: "share this video to <somebody> on messages and do not send" went to the model, which clicked at the
page's Share button for 40 seconds; and speech had written the surname as another word. Every name here is made up, and
nothing is sent."""

import asyncio
import json
import random
import re
import time

import brain_host
import pytest

from tantis import heard_names, sharing
from tantis.brain import share
from tantis.heard_names import Asked, HeardNames, answer, beginnings, best
from tantis.providers.fake import FakeProvider
from test_dec20_evening import button
from test_server import ack, client, send

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# ------------------------------------------------------------------ the names
# (as it is written, how speech may write it)
HEARD = [
    ("Orlin Vacsi", "Orlin Vaxi"), ("Orlin Vacsi", "Orlin Vak See"), ("Orlin Vacsi", "Orlin Vaxey"), ("Tavish Kolodzey", "Tavish Colodzy"), ("Bryn Okafor", "Brynn Oh Ka For"), ("Bryn Okafor", "Bryn Ocafor"),
    ("Milo Quennevik", "Milo Kwenevik"), ("Priya Ramakrit", "Priya Rama Krit"), ("Priya Ramakrit", "Prea Ramacrit"), ("Soren Phipkin", "Soren Fipkin"), ("Ilse Zabrowiki", "Ilsa Zabroviki"), ("Kaito Marusemi", "Kaito Maru Semi"),
    ("Kaito Marusemi", "Kyto Marusemi"), ("Dov Wexelbaum", "Dov Wecksel Baum"), ("Lucian Baptizar", "Lucian Baptisar"), ("Nadia Khouribel", "Nadia Kuribel"), ("Emre Yildizan", "Emre Yildisan"), ("Joaquim Teixela", "Joaquim Teksela"),
    ("Anouk Desrochet", "Anook Desroshay"), ("Pavel Hrubinek", "Pavel Rubinek"), ("Sagan Threlko", "Sagan Trelko"), ("Mirela Cziraki", "Mirella Ziraki"), ("Hollis Nguyentha", "Hollis Nuyenta"), ("Tamsin Gaultrey", "Tamzin Gall Tree"),
    ("Rafe Ellisundo", "Rafe Alice Undo"), ("Cosmo Bellacruz", "Cosmo Bella Cruz"), ("Wren Abubakari", "Ren Abu Bakari"), ("Ezra Schmidtlin", "Ezra Shmitlin"), ("Ines Figueradal", "Inez Figeradal"), ("Leif Ostergren", "Leaf Oster Gren"),
]  # fmt: skip
FIRST = "Orlin Tavish Bryn Milo Priya Soren Ilse Kaito Dov Lucian Nadia Emre Joaquim Anouk Pavel Sagan Mirela Hollis Tamsin Rafe Cosmo Wren Ezra Ines Leif Nora Dan Maria Jordan Casey Mike Sara Kevin Lena Omar".split()
LAST = "Lind Cole Reed Marsh Vance Pell Harrow Tisdale Quill Bram Castellan Dorsey Finch Garrow Holt Iver Jessup Kerrigan Lomax Munro Norwood Oakes Pruitt Rusk Sorrel Thackeray Underhill Voss Whitlock Yarrow".split()


def everybody(seed=1, many=300):
    rng = random.Random(seed)
    people = {n for n, _ in HEARD}
    while len(people) < many:
        people.add(f"{rng.choice(FIRST)} {rng.choice(LAST)}")
    return sorted(people)


def misheard(name, rng):
    """The kinds of slip that speech makes: the same sound in other letters, a vowel, a doubled letter, a cut in the word."""
    slips = [("cs", "x"), ("ck", "k"), ("c(?=[aou])", "k"), ("k(?=[aou])", "c"), ("ph", "f"), ("i$", "y"), ("y$", "ie"), ("z", "s"), ("ee", "ea"), ("e(?=[rln])", "a"), ("i(?=[nlr])", "e"), ("o(?=[rln])", "u"), ("ou", "oo"), ("(?<=[aeiou])([tlnr])(?=[aeiou])", r"\1\1"), ("th", "t"), ("w", "v")]  # fmt: skip
    first, last = name.split(" ", 1)
    rng.shuffle(slips)
    new, done = last.lower(), 0
    for rx, to in slips:
        if done < 2 and (now := re.sub(rx, to, new, count=1)) != new:
            new, done = now, done + 1
    if len(new) >= 8 and rng.random() < 0.3:
        cut = rng.randrange(3, len(new) - 2)
        return f"{first} {new[:cut].capitalize()} {new[cut:].capitalize()}"
    return f"{first} {new.capitalize()}"


def test_the_ones_heard_by_hand():
    people, wrong, asked = everybody(), [], []
    for name, heard in HEARD:
        m = best(heard, people)
        if m.sure and m.sure != name:
            wrong.append((heard, m.sure))
        elif not m.sure:
            asked.append((heard, name, m.near))
    print("asked", asked)
    assert not wrong
    assert len(asked) <= 6 and all(name in near for _, name, near in asked), asked


def test_hundreds_of_slips_never_name_somebody_else_and_are_fast():
    rng, right, asks, lost, wrong, n = random.Random(28), 0, 0, 0, [], 0
    start = time.perf_counter()
    for seed in (1, 2):
        people = everybody(seed)
        for name in people:
            heard = misheard(name, rng)
            if heard.lower() == name.lower():
                continue
            n += 1
            m = best(heard, people)
            if m.sure == name:
                right += 1
            elif m.sure:
                wrong.append((name, heard, m.sure))
            elif name in m.near:
                asks += 1
            else:
                lost += 1
    each = (time.perf_counter() - start) / n
    print(f"slips {n}: right {right}, asked {asks}, not found {lost}, wrong {len(wrong)}; {each * 1000:.1f} ms each")
    assert n > 300 and not wrong
    assert right >= 0.75 * n and lost <= 0.03 * n and each < 0.1


def test_who_is_not_listed_is_never_taken_for_another():
    """The one that was meant is not among them: at most it asks."""
    rng, wrong, n = random.Random(7), [], 0
    for seed in (1, 2):
        people = everybody(seed)
        for name in people:
            n += 1
            for heard in (name, misheard(name, rng)):
                if (m := best(heard, [p for p in people if p != name])).sure:
                    wrong.append((heard, m.sure))
    print(f"not listed {n * 2}: wrong {len(wrong)}")
    assert not wrong


@pytest.mark.parametrize(
    ("heard", "people", "near"),
    [
        ("Jon Reed", ["Joan Reed"], ("Joan Reed",)),  # a common name, so most likely heard right
        ("Dan Marsh", ["Dane Marsh", "Dana Marsh"], ("Dane Marsh", "Dana Marsh")),
        ("Orlin Vaxi", ["Orlin Vacsi", "Orlin Vaksy"], ("Orlin Vacsi", "Orlin Vaksy")),  # two that sound the same
        ("Nora", ["Norah Lind"], ("Norah Lind",)),
        ("Vaxi", ["Orlin Vacsi"], ("Orlin Vacsi",)),  # one word says too little
        ("Orlin Vaxi", ["Orlin"], ("Orlin",)),
        ("Casey Cole", ["Nora Lind", "Orlin Vacsi"], ()),
    ],
)
def test_when_it_asks(heard, people, near):
    m = best(heard, people)
    assert not m.sure and set(m.near) == set(near)


def test_written_to_lately_comes_first():
    people = ["Orlin Vacsi", "Orlin Vaksy"]
    assert best("Orlin Vaxi", people, ["Orlin Vaksy"]).near[0] == "Orlin Vaksy"


@pytest.mark.parametrize(("name", "heard"), HEARD)
def test_a_beginning_brings_them_up(name, heard):
    """Messages finds words by how they begin: one of the few that are typed finds the person."""
    typed = beginnings(heard)
    assert len(typed) <= 5 and any(w.lower().startswith(q.lower()) for q in typed for w in name.split())


# ------------------------------------------------------------------ what was asked
def test_the_answer_to_who_is_meant():
    one, two = Asked(0, "Orlin Vaxi", ("Orlin Vacsi",), "t"), Asked(0, "Dan Marsh", ("Dane Marsh", "Dana Marsh"), "t")
    for said in ("yes", "Yeah, that's him.", "Orlin Vacsi", "Orlin Vaxi", "I meant Orlin Vacsi", "the first one"):
        assert answer(one, said) == "Orlin Vacsi", said
    assert answer(two, "yes") == "" and answer(two, "Dana") == "Dana Marsh" and answer(two, "the second one") == "Dana Marsh"
    for said in ("no", "never mind", "scroll down", "open Safari", "what's the weather", "Casey Jones", "play the next video"):
        assert answer(one, said) == "", said
    assert answer(Asked(0, "Orlin Vaxi", (), "t"), "Orlin Vacsi") == "Orlin Vacsi"  # nobody was found: spelled anew


def test_a_confirmed_name_is_kept_on_this_mac(tmp_path):
    HeardNames(str(tmp_path)).learn("Orlin Bakery", "Orlin Vacsi")
    kept = HeardNames(str(tmp_path))
    assert kept.known("orlin bakery") == "Orlin Vacsi" and not kept.known("Orlin Baker")
    assert (tmp_path / heard_names.FILE).stat().st_mode & 0o077 == 0
    (tmp_path / heard_names.FILE).write_text("broken")
    assert HeardNames(str(tmp_path)).known("Orlin Bakery") == ""


# ------------------------------------------------------------------ the request
@pytest.mark.parametrize(
    "end",
    [" and do not send?", " and don't send it", ", but don't send it yet", " but do not press send", " without sending it", " and don't hit send.", ", I'll send it myself", " and just don't send", " but let me send it"],
)
def test_do_not_send_is_understood(end):
    s = sharing.asked(f"Can you share this video to Orlin Vaxi on messages{end}")
    assert s is not None and (s.how, s.who, s.hold, s.words) == ("messages", "Orlin Vaxi", True, "")


def test_other_requests_are_not_held():
    assert sharing.asked("share this video to Orlin Vaxi on messages").hold is False
    assert sharing.asked("Share this video to Orlin vak see on messages").who == "Orlin Vak See"
    assert sharing.asked("send this to Nora tomorrow on messages") is None
    assert sharing.asked("do not send this video to Nora") is None and sharing.asked("copy the link and don't send it") is None


# ------------------------------------------------------------------ the whole way, with a made-up Messages
class Mac:
    """Messages with these people: its search lists whoever has a word that begins like each word typed."""

    def __init__(self, *people, listed=()):
        self.people, self.listed, self.front, self.lines = people, listed, "Zen", []
        self.typed, self.in_search, self.title, self.searched, self.queries = "", False, "Casey Cole", "", []

    def found(self):
        q = self.searched.lower().split()
        return [p for p in self.people if q and all(any(w.startswith(x) for w in p.lower().split()) for x in q)]

    def controls(self):
        out = [button("", 5, 2, 20, 4, role="AXTextField", placeholder="Search", value=self.searched),
               button("", 50, 85, 30, 6, role="AXTextField", label="Message", placeholder="iMessage", value=self.typed)]  # fmt: skip
        out += [dict(role="AXStaticText", value=f"{p}, See you then, 10:42 AM", x=2, y=50 + 4 * i, w=20, h=3) for i, p in enumerate(self.listed)]
        if self.searched:
            out.append(dict(role="AXStaticText", value="Conversations", x=20, y=10, w=20, h=3, layer="popover"))
            out += [dict(role="AXStaticText", value=v, x=20, y=20 + 4 * i, w=20, h=3, layer="popover") for i, v in enumerate(self.found()[:6])]
        return out

    def run(self, line):
        self.lines.append(line)
        if line.startswith("open "):
            self.front = "Messages"
        elif line.startswith("click "):
            x, y = (int(v) for v in line.split()[1:3])
            self.in_search = y < 15
            if 18 <= y < 45 and self.searched:
                self.title, self.searched = self.found()[(y - 20) // 4], ""
        elif line == "press cmd+a" and self.in_search:
            self.searched = ""
        elif line.startswith("type "):
            text = json.loads(line[5:])
            if self.in_search:
                self.searched = text
                self.queries.append(text)
            else:
                self.typed += text


def go(monkeypatch, tmp_path, mac, *said, before=None):
    """What is said one after the other; (questions of the gate, errors, seconds of the first)."""
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr("tantis.server.session.get_provider", lambda *_: FakeProvider())
    monkeypatch.setattr(share, "to_clipboard", lambda text: None)

    async def no_picture(*a, **kw):
        raise AssertionError("a model was asked to look")

    monkeypatch.setattr("tantis.brain.steps.find", no_picture)
    asked, errors, times, addresses = [], [], [], []

    async def run():
        async with client("drive", drive_consent=True, capabilities=["ax.query"]) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            s.confirmations, s.platform, s.FRONT_SETTLE_S = True, "macos", 0
            s.heard_names = HeardNames(str(tmp_path))
            if before:
                before(s)
            s.state["frontmost_app"] = mac.front

            async def page_address():
                addresses.append(mac.front)
                return VIDEO + "&list=RD1&pp=x"

            async def controls(_frame):
                return mac.controls()

            s.page_address, s.controls, s.ax_title = page_address, controls, None
            for words in said:
                start = time.perf_counter()
                await send(ws, "input.text.append", text=words)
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
                            await send(ws, "confirm.reply", confirm_id=data["confirm_id"], approved=True)
                        elif kind == "error":
                            errors.append(data["message"])
                        elif kind == "computer.label.updated" and data["label"] == "Listening":
                            break
                times.append(time.perf_counter() - start)

    asyncio.run(run())
    assert set(addresses) <= {"Zen"}  # the page is read once, before Messages comes up
    return asked, errors, times


SAID = "Can you share this video to Orlin Vaxi on messages"


def returns(mac):
    return [x for x in mac.lines if x.startswith("press return")]


def test_the_failed_request(monkeypatch, tmp_path):
    mac = Mac("Orlin Vacsi", "Orla Vance", "Nora Lind")
    asked, errors, times = go(monkeypatch, tmp_path, mac, SAID + " and do not send?")
    assert not errors and mac.title == "Orlin Vacsi" and mac.typed == VIDEO
    assert not returns(mac) and not asked and mac.queries == ["Orlin"]
    print("seconds", times)


def test_it_is_sent_under_the_right_name(monkeypatch, tmp_path):
    mac = Mac("Orlin Vacsi", "Nora Lind")
    asked, errors, _ = go(monkeypatch, tmp_path, mac, SAID)
    assert not errors and mac.title == "Orlin Vacsi" and mac.typed == VIDEO and len(returns(mac)) == len(asked) == 1
    assert asked[0].endswith("which sends it to Orlin Vacsi")


def test_somebody_in_the_list_is_searched_by_the_right_name_at_once(monkeypatch, tmp_path):
    mac = Mac("Orlin Vacsi", "Nora Lind", listed=("Nora Lind", "Orlin Vacsi"))
    _, errors, _ = go(monkeypatch, tmp_path, mac, SAID)
    assert not errors and mac.queries == ["Orlin"] and mac.title == "Orlin Vacsi"


def test_a_first_name_heard_wrong_is_found_by_the_surname(monkeypatch, tmp_path):
    mac = Mac("Orlin Vacsi", "Nora Lind")
    _, errors, _ = go(monkeypatch, tmp_path, mac, "Send this video to Oarlyn Vaxi on messages")
    assert not errors and mac.title == "Orlin Vacsi" and "Vax" in mac.queries and "Va" in mac.queries


def test_two_alike_and_it_asks_then_goes_on_and_remembers(monkeypatch, tmp_path):
    mac = Mac("Orlin Vacsi", "Orlin Vaksy")
    asked, errors, _ = go(monkeypatch, tmp_path, mac, SAID, "Orlin Vaksy")
    assert len(errors) == 1 and "Orlin Vacsi" in errors[0] and "Orlin Vaksy" in errors[0] and errors[0].endswith("Who do you mean?")
    assert mac.title == "Orlin Vaksy" and mac.typed == VIDEO and len(returns(mac)) == len(asked) == 1
    mac = Mac("Orlin Vacsi", "Orlin Vaksy")
    _, errors, _ = go(monkeypatch, tmp_path, mac, SAID)
    assert not errors and mac.queries == ["Orlin"] and mac.title == "Orlin Vaksy"


def test_a_weak_likeness_is_asked_and_yes_is_enough(monkeypatch, tmp_path):
    mac = Mac("Joan Reed", "Nora Lind")
    asked, errors, _ = go(monkeypatch, tmp_path, mac, "Share this video to Jon Reed on messages")
    assert errors and errors[0].endswith("Did you mean Joan Reed?") and not asked and not mac.typed and mac.title == "Casey Cole"
    mac = Mac("Joan Reed", "Nora Lind")
    asked, errors, _ = go(monkeypatch, tmp_path, mac, "Share this video to Jon Reed on messages", "yes")
    assert len(errors) == 1 and mac.title == "Joan Reed" and mac.typed == VIDEO and len(asked) == 1


def test_nobody_like_that_and_nothing_is_sent(monkeypatch, tmp_path):
    mac = Mac("Nora Lind", "Casey Cole")
    asked, errors, times = go(monkeypatch, tmp_path, mac, SAID)
    assert "no conversation with Orlin Vaxi" in errors[0] and not asked and not mac.typed and not returns(mac)
    assert len(mac.queries) <= 7
    print("seconds", times)


# ------------------------------------------------------------------ any other message
def message_page(task):
    from test_message_to_a_friend_dec22 import FIELD, SEARCH, Messages

    page = Messages([SEARCH, FIELD], "Some Airline")
    page.task, page._chat_find = task, ""
    page.asked = []
    page.ask_name = lambda *a: page.asked.append(a)
    return page


def test_a_message_that_is_told_finds_them_too():
    from test_message_to_a_friend_dec22 import FIELD, SEARCH, results

    page = message_page("Text Orlin Vaxi that I am late")
    assert page.turn().endswith('type "Orlin"')
    page.shown = [SEARCH, FIELD, *results("Orlin Vacsi", "Mom and Orlin Vacsi")]
    said = page.turn()
    assert said.startswith("click ") and said.endswith('"Orlin Vacsi"') and page.task == "Text Orlin Vacsi that I am late"
    page = message_page("Text Jon Reed that I am late")
    page.turn()
    page.shown = [SEARCH, FIELD, *results("Joan Reed")]
    while "\ntype " in (said := page.turn()):
        pass
    assert said.endswith('Did you mean Joan Reed?"') and page.asked == [("Jon Reed", ["Joan Reed"], "Text Jon Reed that I am late")]


def test_only_groups_and_it_still_says_so():
    from test_message_to_a_friend_dec22 import FIELD, SEARCH, results

    page = message_page("Text Nora Lind that I am late")
    page.turn()
    page._chat_clicked = False  # that click was on the search field
    page.shown = [SEARCH, FIELD, *results("Mom, Dad, and Nora Lind")]
    while "\ntype " in (said := page.turn()):
        page._chat_clicked = False
    assert "just Mom, Dad, and Nora Lind" in said and "I sent nothing" in said
