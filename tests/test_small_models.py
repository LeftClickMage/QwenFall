"""What lets a 4B run tasks: Qwen3.5's own click form, a short prompt, a second
model that points (brain/eyes.py), and the user's "don't" kept by rule."""

import asyncio
import io

import pytest
from PIL import Image

from brain_host import as_brain_host
from qwenfall.brain.eyes import find
from qwenfall.brain.forbidden import forbidden
from qwenfall.brain.prompt import brief_prompt
from qwenfall.commands import NORM1000, model_space, parse_all, points_as_json
from qwenfall.providers.openai_compatible import is_qwen35
from qwenfall.types import Frame
from test_brain import _live, _screen_moves_after_each_action

DONE = 'done "ok"\n'


@pytest.fixture(autouse=True)
def mac(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def frame(w=1280, h=800):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "JPEG")
    return Frame(buf.getvalue(), w, h, 1.0)


# ---- Qwen3.5 -----------------------------------------------------------------
def test_qwen35_points_on_the_grid_like_qwen3_vl():
    assert model_space("qwen3.5:4b") == model_space("qwen3-vl:8b-instruct") == NORM1000
    assert (
        is_qwen35("qwen3.5:9b") and is_qwen35("qwen3.5") and not is_qwen35("qwen3-vl:4b") and not is_qwen35("qwen3.50")
    )


@pytest.mark.parametrize(
    "line, verb, name",
    [
        ('click {"point_2d": [500, 250], "label": "Send button"}', "click", "Send button"),
        ('double {"point_2d": [500, 250]}', "double", None),
        ('{"point_2d": [500, 250], "label": "Bluetooth"}', "click", "Bluetooth"),
        ('click 500 250 "Bluetooth" toggle switch', "click", "Bluetooth"),
        ("click [500, 250]", "click", None),
        ('double (500, 250) "Trip"', "double", "Trip"),
    ],
)
def test_its_own_click_form_is_understood(line, verb, name):
    (c,) = parse_all(line, width=1280, height=800, space=NORM1000)
    assert (c.verb, c.args["x"], c.args["y"], c.args.get("name")) == (verb, 640, 200, name)


def test_a_right_click_after_the_name_stays_one():
    (c,) = parse_all('click 500 250 "Photo" right', width=1000, height=1000, space=NORM1000)
    assert c.args["button"] == "right"


def test_its_history_shows_clicks_in_the_form_it_should_write():
    assert points_as_json('1. click 500 250 "Send"\n2. type "click here"') == (
        '1. click {"point_2d": [500, 250], "label": "Send"}\n2. type "click here"'
    )
    assert points_as_json('click 5 6 "A" right') == 'click 5 6 "A" right'


def test_the_short_prompt_is_not_for_drawing():
    assert "Never send, delete, buy" in brief_prompt("Archive the mail")
    assert brief_prompt("Draw a circle around the total") is None
    assert "which one it is" in brief_prompt("Archive the mail", eyes=True) and "which one it is" not in brief_prompt(
        "x"
    )


# ---- the model that points -----------------------------------------------------
class Eyes:
    def __init__(self, reply):
        self.reply, self.asked = reply, []

    async def stream(self, messages, images=(), max_tokens=0, stop=None):
        self.asked.append(messages[0].content)
        if isinstance(self.reply, Exception):
            raise self.reply
        yield self.reply


@pytest.mark.parametrize(
    "reply, spot",
    [
        ("[250, 500]", (320, 400)),
        ('{"point_2d": [250, 500]}', (320, 400)),
        ("not there", None),
        (OSError("no model"), None),
        ("[2500, 10]", None),
    ],
)
def test_the_click_model_answers_on_the_grid(reply, spot):
    eyes = Eyes(reply)
    assert asyncio.run(find(eyes, "Archive button", frame())) == spot
    assert "Archive button" in eyes.asked[0]


def run(script, eyes, task="archive the mail from the bank", moves=True):
    brain, _, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    brain.eyes = eyes
    if moves:
        _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    return result, [c.raw.split()[1:3] for c in brain._ran]


def test_a_named_click_goes_where_the_click_model_sees_it():
    fr_w, fr_h = 1280, 831
    result, ran = run(['click 100 100 "Archive button"\n', DONE], Eyes("[500, 500]"))
    assert result.status == "done" and ran == [[str(fr_w // 2), str(round(fr_h / 2))]]


def test_without_an_answer_or_a_name_the_planners_point_stands():
    assert run(['click 100 100 "Archive button"\n', DONE], Eyes(OSError("gone")))[1] == [["100", "100"]]
    eyes = Eyes("[500, 500]")
    assert run(["click 100 100\n", DONE], eyes)[1] == [["100", "100"]] and not eyes.asked


def test_another_name_at_the_old_place_is_not_a_repeat():
    """It wrote the place of the mail again and the name of the button."""

    class Two(Eyes):
        async def stream(self, messages, images=(), max_tokens=0, stop=None):
            yield "[900, 100]" if "Archive" in messages[0].content else "[200, 200]"

    _, ran = run(['click 250 160 "mail from the bank"\n', 'click 250 160 "Archive button"\n', DONE], Two(""))
    assert len(ran) == 2 and ran[0] != ran[1]


# ---- what the user said not to do ------------------------------------------------
MAIL, SHOP = "Write a mail to Rosa. Don't send it.", "Add the socks to my cart and reject the cookies"


@pytest.mark.parametrize(
    "task, name, what",
    [
        (MAIL, "Send", "send"),
        (MAIL, "Send button in the compose window", "send"),
        (MAIL, "Sent mail", None),
        (MAIL, "Subject", None),
        ("Send a mail to Rosa", "Send", None),
        ("Clean up without deleting anything", "Delete", "delete"),
        (SHOP, "Accept all", "accept the cookies"),
        (SHOP, "Reject all", None),
        (SHOP, "Accept only necessary", None),
        ("Accept the cookies if it asks", "Accept all", None),
        ("Find a recipe with no nuts for cookies", "Accept all", None),
    ],
)
def test_the_users_no_is_kept(task, name, what):
    assert forbidden(task, [name]) == what


def test_the_key_for_send_is_ruled_out_too():
    assert forbidden(MAIL, [], {"cmd", "return"}) == "send" and forbidden(MAIL, [], {"return"}) is None


def test_a_ruled_out_click_does_not_run_and_the_model_is_told():
    brain, provider, _, _ = _live(
        ['click 600 700 "Send"\n', DONE], early_done_threshold=None, verify_done=False, platform="macos"
    )
    result = asyncio.run(brain.run(MAIL))
    assert result.status == "done" and not brain._ran
    assert "The user said not to send" in provider.calls[1]["messages"][1].content


def test_the_rest_of_a_plan_with_a_ruled_out_click_waits_for_a_new_look():
    script = [
        'click 600 560 "Accept all"\nclick 550 400 "Add to cart"\ndone "ok"\n',
        'click 700 560 "Reject all"\n',
        DONE,
    ]
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(SHOP))
    assert result.status == "done" and [c.args["name"] for c in brain._ran] == ["Reject all"]
    assert "Find the button that rejects them" in provider.calls[1]["messages"][1].content


# ---- pressed once ------------------------------------------------------------------
def press(task, name, times=4, role="AXButton"):
    line = f'click 640 400 "{name}"\n'
    brain, provider, _, _ = _live(
        [line] * times + [DONE], early_done_threshold=None, verify_done=False, platform="macos", max_turns=8
    )

    async def controls(_frame):
        return [dict(x=600, y=380, w=80, h=40, role=role, title=name, enabled=True)]

    brain.controls = controls
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    return len(brain._ran), result, [c["messages"][1].content for c in provider.calls]


def test_a_switch_that_worked_is_not_flipped_back():
    ran, _, told = press("Turn off Bluetooth", "Bluetooth", role="AXSwitch")
    assert ran == 1 and "It is not pressed a second time" in told[2]


@pytest.mark.parametrize(
    "task, name, ran",
    [
        ("Archive the mail from the bank", "Archive", 1),
        ("Put the cheapest headphones in my cart", "Add to cart", 1),
        ("Archive the mails from Anna and the bank", "Archive", 3),
        ("Show me more", "Load more", 4),
    ],
)
def test_archive_is_pressed_once_for_one_mail(task, name, ran):
    assert press(task, name)[0] == ran


def test_a_switch_is_pressed_twice_when_asked():
    assert press("Turn Wi-Fi off and then on again", "Wi-Fi", role="AXSwitch")[0] > 1


# ---- text that went nowhere -----------------------------------------------------------
@pytest.mark.parametrize("role, told", [("AXWebArea", True), ("AXTextField", False), (None, False)])
def test_text_without_a_field_is_reported_and_may_go_in_again(role, told):
    script = ['type "rosa@example.com"\n', 'click 600 600 "To"\ntype "rosa@example.com"\n', DONE]
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    brain.client_focus = lambda: {"role": role} if role else None
    asyncio.run(brain.run("Write a mail to rosa@example.com"))
    assert ("went nowhere" in provider.calls[1]["messages"][1].content) is told
    if told:
        assert [c.verb for c in brain._ran] == ["type", "click", "type"]


# ------------------------------------------------- answers with code and maths
def answers(reply):
    from qwenfall.commands import parse_all, parse_line

    got = parse_all(reply, width=1000, height=1000)
    shown = [c for c in got if getattr(c, "verb", "") == "answer"]
    for c in shown:  # the line that is sent reads the same on the app's side
        assert "\n" not in c.raw and parse_line(c.raw).args["text"] == c.args["text"]
    return [c.args["text"] for c in shown], [getattr(c, "verb", "rejected") for c in got]


CODE = 'Like this:\n```python\ndef hi(s):\n    if s:\n        print("hi", s)\n```'


def test_an_answer_keeps_code_with_quotes():
    """The 4B's right function was rejected for the print("...") in its example (17 December)."""
    from qwenfall.commands import quote

    one_line = 'answer "' + CODE.replace("\n", "\\n") + '"\ndone "answered"'
    assert answers(one_line) == ([CODE], ["answer", "done"])
    assert answers("answer " + quote(CODE) + '\ndone "answered"') == ([CODE], ["answer", "done"])
    twice = 'answer "' + CODE.replace('"', '\\"').replace("\n", "\\\\n") + '"'
    assert answers(twice) == ([CODE], ["answer"])


def test_an_answer_over_several_lines_keeps_its_indentation():
    assert answers(f'answer "{CODE}"\ndone "answered"') == ([CODE], ["answer", "done"])
    # A quote by itself and a \n inside the code do not end or break it.
    odd = "So:\n```\ndef q(x):\n    return '\"' + x.replace('\\n', ' ')\n```"
    assert answers(f'answer "{odd}"\ndone "answered"') == ([odd], ["answer", "done"])
    # No closing quote, and a reply cut at the length limit: shown as far as it goes.
    assert answers(f'answer "{CODE}\ndone "answered"') == ([CODE], ["answer", "done"])
    assert answers('answer "First\nthen') == (["First\nthen…"], ["answer"])


def test_other_answer_lines_stay_as_they_were():
    assert answers('answer "It is 4." @sum keep')[0] == ["It is 4."]
    assert answers('answer "Split on \\\\n."')[0] == ["Split on \\n."]
    assert len(answers('answer "' + "word " * 1000 + '"')[0][0]) <= 4000
    assert answers('answer "So it is 4." done "answered"')[0] == ["So it is 4."]


def test_code_outside_a_code_block_gets_one():
    bare = "The fix:\\n\\nimport re\\n\\ndef f(x):\\n    y = x\\n\\n    return y\\n\\nIt returns y."
    want = "The fix:\n\n```python\nimport re\n\ndef f(x):\n    y = x\n\n    return y\n```\n\nIt returns y."
    assert answers(f'answer "{bare}"')[0] == [want]
    split = "So:\\ndef f(x):\\n    if '\\n' in x:\\n        return 1\\nThat's it."
    want = "So:\n```python\ndef f(x):\n    if '\\n' in x:\n        return 1\n```\nThat's it."
    assert answers(f'answer "{split}"')[0] == [want]
    prose = "You can import a file.\\n  - from the menu\\nclass starts at 9"
    assert answers(f'answer "{prose}"')[0] == [prose.replace("\\n", "\n")]


@pytest.mark.parametrize("task, stops", [("write a function ok(s)", True), ("write ok 50 times", False)])
def test_a_reply_that_repeats_itself_is_stopped(task, stops):
    """The 9B wrote its example line until the length limit: 149 seconds instead of 13."""
    seen = []
    brain, provider, _, _ = _live("", early_done_threshold=None, verify_done=False, platform="macos", draw=True)

    async def stream(messages, **kw):
        yield 'answer "Here:\\n```python\\ndef ok(s):\\n    return True'
        for _ in range(60):
            seen.append(1)
            yield '\\nprint(ok("()[]{}"))   # True'

    provider.stream = stream
    result = asyncio.run(brain.run(task))
    assert result.status == "done" and (len(seen) < 20) == stops
    assert brain.answer.startswith("Here:\n```python\ndef ok(s):\n    return True\n") and brain.answer.endswith("\n```")
    assert (brain.answer.count("print(") <= 2) == stops


def test_what_counts_as_repeating():
    from qwenfall.brain.stream_guard import looping

    assert looping("x = f(1)\\nprint(x)\\n" * 20) > 200
    assert not looping("a, b and c. " * 3) and not looping("-" * 600)
    assert not looping("".join(f"row {i}: {i * i}\\n" for i in range(80)))


def test_a_line_break_in_a_string_of_code_stays_in_it():
    """One-line answers: '\\n' in the 9B's csv function arrived as a real line break."""
    got = answers(
        "answer \"So:\\n```python\\ndef f(x):\\n    if '\\n' in x or ',' in x:  # don't split\\n        return x\\n```\""
    )[0]
    assert got == ["So:\n```python\ndef f(x):\n    if '\\n' in x or ',' in x:  # don't split\n        return x\n```"]


@pytest.mark.parametrize(
    "task, first, again",
    [
        ("Evaluate the integral of 2x from 0 to 1", 'note "x^2 from 0 to 1 is 1"\ndone "answered"\n', True),
        ("When is my dentist appointment?", 'click 100 100\ndone "opened the mail"\n', True),
        ("Look up Skeppy on YouTube", 'click 100 100\ndone "searched"\n', False),
        ("Evaluate the integral of 2x from 0 to 1", 'answer "It is 1."\ndone "answered"\n', False),
    ],
)
def test_done_without_the_answer_asks_for_it_once(task, first, again):
    script = [first, 'answer "It is 1."\ndone "answered"\n']
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos", draw=True)
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    assert result.status == "done" and len(provider.calls) == 1 + again
    if again:
        assert brain.answer == "It is 1." and "cannot read your notes" in provider.calls[1]["messages"][1].content


def test_the_rules_for_maths_and_code_come_only_when_asked_for():
    for task in (
        "Solve the problem on my screen",
        "Fix the bug in this function",
        "what is 3 times 4",
        "Do number 12 for me",
    ):
        assert "not LaTeX" in brief_prompt(task)
    for task in ("Turn off Bluetooth", "Add the cheapest headphones to the cart", "Open youtube, look up mrbeast"):
        assert "not LaTeX" not in brief_prompt(task)


def test_a_problem_to_solve_and_then_pick_on_the_page_may_be_clicked():
    # It said it had clicked and submitted, and never did: "the page is not a form".
    asked = brief_prompt(
        "Can you do this problem and then click on the correct answer and then press on submit quickly?"
    )
    assert "not a form" not in asked and "round button or box of the right choice" in asked and "not LaTeX" in asked
    only = brief_prompt("Solve the problem on my screen")
    assert "not a form" in only and "round button" not in only


def test_a_small_planner_on_this_mac_gets_the_pointing_model(monkeypatch):
    from qwenfall.brain import eyes

    class Planner:
        brief, base_url = True, "http://localhost:11434/v1"

    monkeypatch.setattr(eyes, "_installed", {"http://localhost:11434": {"lfm3-vl:2b", "qwen3.5:4b"}})
    assert eyes.local_pointer(Planner()) == "ollama:lfm3-vl:2b"
    monkeypatch.setattr(eyes, "_installed", {"http://localhost:11434": {"qwen3.5:4b"}})
    assert eyes.local_pointer(Planner()) == ""  # not installed: the planner points itself
    Planner.base_url = "https://api.example.com/v1"
    assert eyes.local_pointer(Planner()) == ""  # not on this Mac
    Planner.brief, Planner.base_url = False, "http://localhost:11434/v1"
    assert eyes.local_pointer(Planner()) == ""  # a big model points well enough


def test_a_numbered_problem_wants_an_answer():
    from qwenfall.brain.answers import wants_answer

    for task in ("Solve problem 7 on my screen", "Do number 12 for me", "Can you solve problem 3", "Question 4"):
        assert wants_answer(task)
    for task in ("Click question 4", "Type the answer to problem 3 in the box", "Set the number to 4"):
        assert not wants_answer(task)


@pytest.mark.parametrize("moves, told", [(True, True), (False, False)])
def test_a_search_that_went_in_is_not_submitted_again(moves, told):
    script = ['click 100 100\ntype "mrbeast"\npress return\n', 'done "searched"\n']
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.brief = True
    if moves:
        _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("Look up mrbeast"))
    assert ("press return worked" in provider.calls[1]["messages"][1].content) == told


@pytest.mark.parametrize(
    "name, brief, count",
    [
        ("search field", True, 3),
        ("YouTube search bar", True, 3),
        ("Search button", True, 1),
        ("search field", False, 1),
    ],
)
def test_a_new_search_replaces_the_old_one(name, brief, count):
    """Words like "now look up skeppy", typed after the last search: "mrbeastskeppy"."""
    brain, provider, _, _ = _live(
        [f'click 100 100 "{name}"\n', 'done "x"\n'], early_done_threshold=None, platform="macos"
    )
    provider.brief = brief
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("now look up skeppy"))
    assert brain._ran[0].raw.endswith(" x3") == (count == 3)  # what the Mac gets
    assert brain._ran[0].args["count"] == count and "x3" not in brain._ran[0].as_written


@pytest.mark.parametrize(
    "task, words",
    [
        ("Open youtube, look up mrbeast", "mrbeast"),
        ("now look up skeppy", "skeppy"),
        ("Look up Skeppy on YouTube.", "Skeppy"),
        ("Search YouTube for funny cats", "funny cats"),
        ("Go on reddit and look for cats", "cats"),
        ("Turn off Bluetooth", None),
    ],
)
def test_the_words_of_a_search(task, words):
    from qwenfall.websites import search_words

    assert search_words(task) == words


SEARCH = 'click 100 100 "search field"\ntype "mrbeast"\npress return\n'
RESULTS = 'open "https://www.youtube.com/results?search_query=mrbeast"\n'


@pytest.mark.parametrize(
    "task, first, finished",
    [
        ("Open youtube, look up mrbeast", SEARCH, True),
        ("Open youtube, look up mrbeast", RESULTS, True),
        ("Look up mrbeast", SEARCH, False),  # no website named: perhaps the user wants to be told
        ("On youtube, look up mrbeast and click the newest video", SEARCH, False),  # more to do
        ("On youtube, look up mrbeast and click the newest video", RESULTS, False),
        ("Open youtube, look up skeppy", SEARCH, False),  # other words
        ("Who is on youtube as mrbeast? Look up mrbeast", SEARCH, False),  # the user wants an answer
    ],
)
def test_a_task_that_was_one_search_ends_when_it_went_in(task, first, finished):
    script = [first, 'answer "A video maker."\ndone "x"\n']
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos", draw=True)
    provider.brief, brain.cfg.app_client = True, True
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    assert result.status == "done" and len(provider.calls) == (1 if finished else 2)


def test_search_words_wait_for_a_click_into_the_field():
    from qwenfall.brain.answers import FOLLOWS_UP

    script = ['type "skeppy"\npress return\n', SEARCH.replace("mrbeast", "skeppy")]
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.brief = True
    # As the server puts them there, after "Open youtube, look up mrbeast".
    brain.hints += ["- User asked: 'Open youtube, look up mrbeast'", FOLLOWS_UP]
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run("now look up skeppy"))
    assert result.status == "done" and [c.verb for c in brain._ran] == ["click", "type", "press"]
    assert "Nothing was typed" in provider.calls[1]["messages"][1].content


@pytest.mark.parametrize("focus, held", [(None, True), ({"role": "AXTextField"}, False)])
def test_typing_at_a_website_waits_for_a_click(focus, held):
    """Typed at the page itself, every space scrolled it."""
    script = ['open "https://youtube.com"\n', 'type "Mr. Beast new video"\n', 'done "x"\n']
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.brief = True
    brain.client_focus = lambda: focus
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("On youtube, find Mr. Beast and play his new video"))
    assert ("type" in [c.verb for c in brain._ran]) is not held


YT = "https://www.youtube.com/results?search_query="


@pytest.mark.parametrize(
    "said, address",
    [
        (
            "Can you open up YouTube and then pull up Mr. Beast? New video.",
            None,
        ),  # his newest video, not a search (19 December)
        (
            "I have YouTube opened up on my main page. Can you find me NickDio Giovanni's new video?",
            None,
        ),
        ("Open youtube, look up mrbeast", YT + "mrbeast"),
        ("Look up Skeppy on YouTube.", YT + "Skeppy"),
        ("Hey QwenFall, search YouTube for funny cats please", YT + "funny+cats"),
        ("Find me a phone case on Amazon", "https://www.amazon.com/s?k=phone+case"),
        ("Pull up YouTube.", "https://www.youtube.com"),
        ("Can you open YouTube?", "YouTube"),
        ("Look up mrbeast on youtube and play the first video", None),
        ("Open youtube and play the newest mrbeast video", None),
        ("Look it up on youtube", None),
        ("Find the bug in the code on GitHub", None),
        ("Show me how to post on reddit", None),
        ("I have YouTube open. Click on the first video.", None),
        ("Look up who won the world cup", None),
        ("Go to problem 5", None),
    ],
)
def test_one_search_on_a_site_needs_no_model(said, address):
    from qwenfall import instant

    found = instant.match(said, platform="macos")
    assert (found and (found.kind, found.text)) == (address and ("open", address))


def test_a_request_that_refers_to_nothing_is_never_a_follow_up():
    from qwenfall.brain.answers import may_follow_up

    for new in (
        "I have YouTube opened up on my main page. Can you find me NickDio Giovanni's new video?",
        "Find me a chocolate cake recipe",
        "Who is the president of the United States?",
    ):
        assert not may_follow_up(new)
    for more in ("click on the second one", "now look up skeppy", "use Safari instead of Chrome", "And in Boston?"):
        assert may_follow_up(more)


def test_a_small_model_does_not_see_the_list_of_recent_tasks():
    from qwenfall.config import Config
    from qwenfall.server.session import Session

    async def hints(provider):
        s = Session(Config(provider=provider, decider="local"))
        s.memory = "Stated preferences: I use Arc\nRecent tasks (newest first): look up mrbeast | Open Zen."
        text = "\n".join(s.brain(planning=True).hints)
        await s.close()
        return "I use Arc" in text, "mrbeast" in text

    assert asyncio.run(hints("ollama:qwen3.5:4b")) == (True, False)
    assert asyncio.run(hints("lmstudio:big")) == (True, True)


def test_search_addresses_are_shown_only_for_a_search():
    assert "search_query" in brief_prompt("Open youtube, look up mrbeast")
    for task in ("Turn off Bluetooth", "Add the cheapest headphones to the cart", "who is the president"):
        assert "search_query" not in brief_prompt(task)


@pytest.mark.parametrize(
    "address, task, page",
    [
        (
            "https://youtube.com",
            "Open youtube, look up mrbeast",
            "https://www.youtube.com/results?search_query=mrbeast",
        ),
        (
            "https://www.reddit.com/",
            "Go on reddit and look for funny cats",
            "https://www.reddit.com/search/?q=funny+cats",
        ),
        ("https://youtube.com", "Look up skeppy on youtube and click the newest video", None),
        ("https://youtube.com", "Open youtube", None),
        ("https://youtube.com/feed/history", "Open youtube, look up mrbeast", None),
        ("https://example.com", "Open example.com, look up mrbeast", None),
    ],
)
def test_one_search_on_a_site_opens_its_results(address, task, page):
    from qwenfall.websites import results_address

    assert results_address(address, task) == page


def test_the_front_page_a_small_model_opens_becomes_the_results():
    brain, provider, _, _ = _live(['open "youtube.com"\n', 'done "x"\n'], early_done_threshold=None, platform="macos")
    provider.brief, brain.cfg.app_client = True, True
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run("Open youtube, look up mrbeast"))
    assert [c.raw for c in brain._ran] == ['open "https://www.youtube.com/results?search_query=mrbeast"']
    assert result.status == "done" and len(provider.calls) == 1


@pytest.mark.parametrize("brief", [True, False])
def test_a_small_model_does_not_read_its_old_notes(brief):
    script = ['note "The page shows results"\nclick 100 100 "First result"\n', 'done "opened"\n']
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.brief = brief
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("Open the first result"))
    told = provider.calls[1]["messages"][1].content
    assert "click 100 100" in told and ("The page shows results" in told) != brief


def test_c_code_gets_a_code_block_too():
    join = "#include <string.h>\nchar *join(const char *a) {\n    if (a) {\n        a++;\n    }\n\n    return 0;\n}"
    assert answers('answer "The fix:\n\n' + join + '\n\nDone (see above)."\n')[0] == [
        f"The fix:\n\n```\n{join}\n```\n\nDone (see above)."
    ]
    for prose in ("Use f(x) = {1, 2}.\nThen sum it.", "The set {a, b} (both) is closed.\nSo it holds."):
        assert answers(f'answer "{prose}"\n')[0] == [prose]


@pytest.mark.parametrize("end", ['\ndone "solved"\n', ""])
@pytest.mark.parametrize("first", ["Here is the code.", 'answer "Here is the code."'])
def test_a_solution_written_without_the_answer_command_is_shown(first, end):
    code = "```c\nint two(void) {\n    return 2;\n}\n```"
    brain, provider, _, _ = _live(
        [f"{first}\n\n{code}\n{end}", 'answer "worse"\n'],
        early_done_threshold=None,
        verify_done=False,
        platform="macos",
        draw=True,
    )
    provider.brief = True
    result = asyncio.run(brain.run("Solve problem 7 on my screen"))
    assert result.status == "done" and len(provider.calls) == 1
    assert brain.answer == f"Here is the code.\n\n{code}"


@pytest.mark.parametrize(
    "task, carried",
    [
        (
            "Can you do some research for me? Look up best places to go in New Jersey, take the summary, "
            "and then put it into a notes app and a new app note.",
            True,
        ),
        ("Look up facts about Mars and write a short summary of them in a new note", True),
        ("Find out some interesting information about Mars and put it in my notes app", True),
        ("google things to do in new jersey, then make a new note with the top 3", True),
        ("search for milk in my notes", False),
        ("find my trip note and add sunscreen to it", False),
        ("make a new note that says buy milk", False),
        ("Look up Nick DiGiovanni on YouTube", False),
    ],
)
def test_reading_one_place_and_writing_in_a_note_gets_its_own_rule(task, carried):
    from qwenfall.brain.prompt import CARRYING, brief_prompt, carries

    assert carries(task) is carried
    assert (CARRYING in brief_prompt(task)) is carried


WORKING_OUT = "Let me see. r'(t) = <-3 sin t, 3 cos t, 4>, so step {i} gives {i} + 5. "


@pytest.mark.parametrize("note", [True, False])
@pytest.mark.parametrize("learns", [True, False])
def test_working_that_never_becomes_an_answer_is_asked_for_once_and_then_shown(note, learns):
    """17 December: four replies cut off at the length limit, two minutes, and nothing on screen."""
    asked, sent = [], []
    brain, provider, _, _ = _live("", early_done_threshold=None, verify_done=False, platform="macos", draw=True)
    provider.brief = True

    async def stream(messages, **kw):
        asked.append(str(messages))
        if learns and len(asked) == 2:
            yield 'answer "5 times 2π\\nis 10π: B"\ndone "answered"'
            return
        if note:
            yield 'note "'
        for i in range(60):
            sent.append(len(asked))
            yield WORKING_OUT.format(i=i)

    provider.stream = stream
    result = asyncio.run(brain.run("Which is the correct answer choice and explain?"))
    # Shown as it is, it is written again without the second thoughts (brain/clean.py).
    assert result.status == "done" and len(asked) == (2 if learns else 3)
    assert learns or "Below is a draft answer" in asked[2]
    assert "The user saw nothing of your last reply" in asked[1]
    assert (sent.count(1) < 20) == note  # a long note is not waited for
    if learns:
        assert brain.answer == "5 times 2π\nis 10π: B"
    else:
        assert brain.answer.startswith("r'(t) = <-3") and "step 40" in brain.answer and "Let me see" not in brain.answer


def test_a_short_note_and_a_task_that_acts_are_left_alone():
    from qwenfall.commands import LineParser

    parser = LineParser(1000, 800)
    parser.feed('note "The problem asks for the length.')
    assert 0 < parser.open_note < 100
    parser.feed('"\nanswer "It is ' + "long " * 300)
    assert parser.open_note == 0


@pytest.mark.parametrize(
    "task, chat",
    [
        ("This is a test.", True),
        ("Testing, testing, 1 2 3", True),
        ("hey QwenFall", True),
        ("QwenFall", True),
        ("QwenFall, thanks!", True),
        ("QwenFall, open Notes", False),
        ("Thanks!", True),
        ("How are you?", True),
        ("Can you hear me?", True),
        ("Qwenfall, this is a test", True),
        ("test the login page", False),
        ("hi, open youtube", False),
        ("thanks, now open youtube", False),
        ("this is a test of the email to Anna, send it", False),
        ("Write a test for this function", False),
        ("okay open safari", False),
    ],
)
def test_small_talk_is_told_from_requests(task, chat):
    from qwenfall.brain.answers import is_chat
    from qwenfall.brain.prompt import CHAT, brief_prompt

    assert is_chat(task) is chat
    assert (CHAT in brief_prompt(task)) is chat


def test_small_talk_never_acts_whatever_the_model_makes_of_it():
    """17 December: "This is a test." typed the pointer's position into the app in front and pressed return."""
    asked = []
    brain, provider, _, _ = _live("", early_done_threshold=None, verify_done=False, platform="macos", draw=True)
    provider.brief = True

    async def stream(messages, **kw):
        asked.append(str(messages))
        if len(asked) == 1:
            yield 'note "The user wants to write every X Y on the 0-1000 grid. The cursor is at 744 139."\n'
            yield 'type "744 139"\npress return\n'
        else:
            yield 'answer "Got it, I can hear you. What would you like me to do?"\ndone "replied"'

    provider.stream = stream
    result = asyncio.run(brain.run("This is a test."))
    assert result.status == "done" and brain.answer == "Got it, I can hear you. What would you like me to do?"
    assert not [c for c in brain.confirmed if c.startswith(("type", "press"))]
    assert "the user is only talking to you" in asked[1]


def test_later_qwen3_releases_are_one_family():
    # 17 December: qwen3.8:27b was taken for a model that points in pixels.
    for m in ["qwen3.8:27b-nvfp4", "qwen3.6:35b", "qwen3.5:4b"]:
        assert is_qwen35(m) and model_space(m) == NORM1000
    assert not is_qwen35("qwen3:8b") and not is_qwen35("qwen3.50")


def test_a_model_that_thinks_first_writes_a_short_answer():
    # 18 December: the 27B solver at xhigh, 16/16 either way; 43 words instead of 107, 14 s instead of 19 s.
    from qwenfall.brain.prompt import FULL_WORKING, THOUGHT_WORKING, brief_prompt

    task = "Solve problem 3 on my screen"
    assert FULL_WORKING in brief_prompt(task) and THOUGHT_WORKING not in brief_prompt(task)
    assert THOUGHT_WORKING in brief_prompt(task, thinks=True) and FULL_WORKING not in brief_prompt(task, thinks=True)
