"""Steps that code carries out for a small model, one line a turn: reading the
page behind a search result, deleting the user's own comment, and working
through the questions of an exam. Each method returns the next line to run, or
"" when the model is to write it. The models only answer small questions on
the way (look.py, exam.py), and what a click did is looked at before the next.
"""

from __future__ import annotations

import asyncio
import re
import time
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from ..about_page import PageAbout, from_site, front_page, page_about
from ..activity import place
from ..commands import NORM1000, Command, format_command, parse_line, quote
from ..engines import engine
from .. import heard_names, search_engine, volume
from ..instant import empty_spot, is_browser, player_muted, player_shows, skip_ad_button, video_lines
from ..open_links import instant_link
from ..skips import Landing, Skip, clock, first_keys, key_speed, keys_left, pressed, seek_bar, video_at
from ..product_asks import product_ask
from ..research_asks import asks as research_ask
from ..said_before import points
from ..types import Frame
from ..websites import engine_of, google_search, is_results, of_an_engine, search_words, searched_for, searched_from, start_page, website
from . import exam as ex
from . import page_asks
from . import comments, destination, from_memory, in_short, noted, pages, research_page, research_paper, sources, thing_asks
from . import video_asks as va
from .about_several import SeveralPages, same_search
from .aim import FIELD_ROLES, TEXT_ROLES, _usable, covers
from .answers import FOLLOWS_UP, chat_with, is_group, is_their_chat, same_name, wants_lookup
from .cards import covered, name_of, stems
from .eyes import find
from .apply import ApplySteps
from .forms import FormSteps
from .lookup_asks import finds
from .look import _ask, _or_nothing, answer_from_page, blank_page, covered_by_popup, find_on_page, youtube_video
from .not_in_video import says_absent
from .prompt import asks_us, carries, looks_up, may_need_facts, page_is_here
from .products import ProductSteps
from .research_paper import PaperSteps
from .source_dates import better_query, published, rank
from .stages import Stages, which_question
from .sheet import AT_ONCE, SheetSteps, browser_tabs, lettered, solve, tabs_over_page, update_box
from .videos import channel_search, first_handle, hunt_for, like_the_name, open_title, same_page, same_picture, same_title, topic_search, whose_video
from .views import asks_views, of_the_open_one
from .writing import type_lines

CUT_AT = 119  # the app lists 120 characters of a text at most (LiveSupport.swift, ElementContext.nameLimit)

AD_S = 25.0  # for an ad to end, or to be skipped by the user, before a skip in the video
READ_SCREENS = 3  # of a page that a search led to
ABOUT_TRIED = 3  # pages for "a website about X", when one turns out to be about something else
RESULTS_TRIED = 3  # websites, one after the other, before the results page itself
RESULTS_WAIT = 5  # seconds, at most, for the results to come
POPUPS = 2  # closed on one page, at most
POPUP_SCREENS = 2  # of a page, whose picture is asked about one
# What closes a pop-up. Cookies are turned down, never taken for the user.
CLOSES = re.compile(
    r"\W*(?:close|close (?:dialog|modal|pop-?up|this|window|banner|overlay|ad|sign-?up|newsletter|form)|dismiss|no,? thanks?(?: you)?|not now|maybe later"
    r"|skip|[x×✕✖]|reject all|reject|decline|continue without (?:accepting|subscribing|signing up|supporting us)|i'?m not interested|no,? i'?m good|got it)\W*",
    re.I,
)
_CLOSE_FIRST = re.compile(r"\W*(?:close.*|[x×✕✖]|dismiss|no,? thanks?.*|not now|reject all)\W*", re.I)
# Inside the pop-up's own box more words close it: "No thanks, I don't want tips", "Close chat",
# "Continue in browser" (the bench of 20 December). Elsewhere on the page "Close look at sodium" is a link.
CLOSES_IN_BOX = re.compile(
    r"\W*(?:close\b.{0,30}|no,? thanks?\b.{0,40}|not now\b.{0,20}|maybe later\b.{0,20}|skip\b.{0,20}|x close|close x"
    r"|continue (?:in|on|to|with|reading (?:in|on)) (?:the )?(?:browser|web|website|site|mobile (?:web|site))\b.{0,20}|stay (?:on|in) (?:the |this )?(?:browser|site|website|web|page)\b.{0,20}"
    r"|(?:use|go to) (?:the )?(?:website|browser|mobile site)|block|don'?t allow|continue to (?:the )?(?:site|website|article))\W*",
    re.I,
)
_OPEN_ON = re.compile(
    r"\W*(?:(?:can|could|would|will) you\s+|please\s+)?(?:open|go to|pull up|bring up|visit|take me to|load)\s+(?:up\s+)?(?P<name>[^,;:?!]+?)"
    r"\s+(?:on|in|using|with)\s+(?:the\s+)?(?P<browser>[a-z]+(?: [a-z]+)??)(?:\s+(?:browser|app))?(?:,?\s+please)?[\s.!?]*",
    re.I,
)
SUBMIT_DOES = "sends in or checks the answer to this one question"
_HEADING = re.compile(
    r"\W*(?:question|problem|exercise)\s*#?\s*(\d{1,3})\W*", re.I
)  # alone: a heading, not "Question 3 of 12"
_CHOICE = re.compile(r"\W*([A-J])\)?(?:[.):]|\s|$)")
_CHAT_FIELD = re.compile(
    r"\W*(?:ask (?:gemini|copilot|anything|grok|perplexity)|enter a prompt.*|message (?:chatgpt|copilot|deepseek|claude)|reply to claude|how can i help.*|ask .{1,20}|type your message.*|chat with .{1,20})\W*",
    re.I,
)
CHAT_WAIT_S = 150.0  # Gemini may think a minute or two before its one line
CHAT_STILL_S = 45.0  # nothing new in the chat's reply for so long: it is stuck
CHAT_STILL_BUSY_S = 90.0  # ... with its Stop button there: it may be thinking
CHAT_SENT_LOOKS = 4  # looks, 1.5 s apart, for a sign that the question reached the chat
CHAT_ASKS = 3  # the same question goes to the chat three times at most
_SEARCH_FIELD = re.compile(r"\W*search\W*", re.I)
_SEEKS_SOMETHING = re.compile(r"\b(?:find|search|look(?:ing)?\s+(?:up|for)|look-?up|locate|track\s+down|shop(?:ping)?\s+for)\b", re.I)
_MESSAGE_FIELD = re.compile(r"\W*(?:i?message|text message|rcs message|message)\W*", re.I)
_LINK_END = re.compile(r"\s*https?://\S+\s*$")  # a link that ends a message: Messages may draw it as a preview in its field
_ATTACHED = "\ufffc"  # what stands for anything attached, in a field's value
_NOT_A_CHAT = re.compile(r"\W*(?:messages? (?:with|in|from)|photos?|links?|locations?|documents?)\b", re.I)
CHAT_CLICKS = 4  # on the person in the results, when the app refuses the click
MESSAGE_PROMPT = """The user asked: {task}
Write the text message for {who}, with the facts this page shows. Reply with only the message, one to three short sentences, as the user would write it."""
POPUP_CLOSE = "the button that closes the pop-up over the page: its X, or No thanks"
KNOWN_PROMPT = """{task}
Answer that from what you know, in a concise way: one short sentence, then at most four lines that begin with "- ". If you do not know it, reply none."""
KNOWN_NOTE = "(I could not read it on the web, so this is from what I know.)"
NOT_READ = "could not read it on the web. Names, prices and other facts like these have to be read there, so I am not giving any from memory."
READ_SCROLL = 800  # of 1000: the next part, with a little of the last
HUNT_SCROLL = 600  # towards a choice: less, so that it is not passed
COPY_SCREENS = 4  # of a question in words, copied for the chat
# Not the bare answer: how it is worked out, or what the question says.
_WANTS_HOW = re.compile(r"\b(?:explain\w*|how|why|walk me|steps?|help me|understand|get this|show (?:me )?(?:your|the) work|break (?:it|this)|what (?:question|problem|number) ?#?\d+ (?:is|says|asks|means))\b", re.I)
_SEVERAL = re.compile(r"\b(?:questions|problems|exercises|answers|all|every|each|these|those)\b", re.I)
BAR = 0.03  # of the screen: the top of a window, with its red and yellow buttons
EXAM_SCREENS = 5  # of one question: pictures for the chat, scrolls to a choice or to Submit
COMMENT_SCREENS = 5
GEMINI_SUMMED = "Summary's up in the Ask panel"
GEMINI_ANSWERED = "Answer's up in the Ask panel"
TRANSCRIPT_SCREENS = 6
GEMINI_WAIT_S = 45.0
NO_VIDEO_TO_ASK = "There is no YouTube video open in front, so there is no Ask panel to use."
PANEL_SCROLLS = 2  # to the Ask panel below the video, in theater mode, when the page does not say where it is
PANEL_BRINGS = 5  # scrolls that put Ask's button or its field well into view, by where the page says it is
ASK_COMES_S = 7.0  # for the buttons under a video that is still loading
NO_ASK_S = 2.5  # the other buttons are there, and Ask has not come after them: this video has none
ASK_PRESSES = 3  # of the Ask button: one, and two more when the panel was open already or did not open
_PANEL = re.compile(r"\bAI can make mistakes\b", re.I)  # the line above the panel's field
# 25 December: a panel that was just opened has no such line yet, only these two. It passed for closed, so Ask was pressed
# again, and that closed it.
_READY = re.compile(r"\W*(?:summari[sz]e (?:the|this) video|recommend related (?:content|videos))\W*", re.I)
_PANEL_TOP = re.compile(r"\W*ask about this video\W*", re.I)  # its heading
_READY_SUM = re.compile(r"\W*summari[sz]e (?:the|this) video\W*", re.I)
# YouTube's controls, by their names (looked up on the page, 20 December).
_VIDEO_PAGE = re.compile(
    r".*\b(?:dislike this video|theater mode|cinema mode)\b.*|(?:pause|play)\W+(?:keyboard shortcut\W+)?k\W*|show transcript",
    re.I,
)
_ASK = re.compile(
    r"\W*ask(?:\s+(?:ai|gemini|youtube|questions?|about\s+(?:this|the)\s+video|(?:a\s+)?questions?\s+about\s+(?:this|the)\s+video))?\W*",
    re.I,
)
_ASK_FIELD = re.compile(r"\W*ask\b.{0,60}", re.I)
_OTHER_FIELD = re.compile(r"\b(?:search|comment|reply|chat|address|find)\b|^load in progress", re.I)  # the last: Ask's own, while its panel loads
_MORE = re.compile(r"\W*(?:show )?more\W*", re.I)
_TRANSCRIPT = re.compile(r"\W*(?:show|open) transcript\W*", re.I)
_LESS = re.compile(r"\W*(?:show )?less\W*", re.I)
# The row over the description: its "more" is the first one under that. The closed menu at the side has a "Show more" too.
# A channel that the user has subscribed to has a bell in the place of Subscribe ("Current setting is personalized notifications. ...").
_VIDEO_ROW = re.compile(r"\W*(?:dislike this video|like this video\b.*|(?:un)?subscribed?\b.*|join this channel|current setting is\b.*\bnotifications?\b.*)", re.I)
_JUST_MORE = re.compile(r"\W*more\W*", re.I)  # its name today; the side menu's is "Show more"
LISTED_SCREENS = 9  # towards a button for the transcript that the page has, under a long description
UNLISTED_SCREENS = 2  # gone through, once the open description turned out to have no button for a transcript

# Google's own box at the top has these, newer than any page.
_QUICK_FACT = re.compile(
    r"\b(?:weather|temperature|forecast|rain(?:ing)?|what time|time (?:is it|in)|time zone|sunrise|sunset|score|stock|share price|exchange rate|convert|in (?:usd|eur|dollars|euros)"
    r"|how (?:do you|to) spell|definition of|what does \w+ mean|how far|distance|capital of|population of|phone number|opening hours|open (?:now|today|until))\b",
    re.I,
)
_AN_ADDRESS = re.compile(r"^\W*https?://|\bgoogle\.[a-z.]+/search\b", re.I)  # no title of a result
RESULT_PROMPT = """The user asked: "{task}"
The screenshot shows a page of search results. Which result has to be opened so that its own page shows the answer? Take the website the user named, if one of the results is from it; else the most official or most detailed one. Never an ad ("Sponsored"), never a video and never YouTube: a website with text. Reply with the titles of the best three, the best one first, each on its own line, copied from the screenshot and nothing else. Reply none if this is not a list of results."""

SEARCH_PROMPT = """The user of a computer said: "{task}"
Which words should be typed into Google to find that out? Keep every name as it is, and the website they mention. Leave out what is to be done with it afterwards (a note, a summary). At most 8 words. Reply with only the search words."""
NOTE_PROMPT = """The user said: "{task}"
Write the note they want, from this web page alone. First line: what it is about, in a few words. Then one line for each fact, beginning with "- ", at most six, with the exact names and numbers from the page. Only what they asked for. Nothing about the note itself, the page or the user. If the page does not show it, reply only: none."""
# Already on the screen, or on this Mac: nothing to search for.
_ON_THIS_MAC = re.compile(
    r"\b(?:this|that|the current|my|open) (?:\w+ )?(?:page|site|website|article|video|tab|screen|note|file|document|email|message|exam|problem|question|pdf)s?\b|\bon (?:my|the) screen\b|\byoutube\b",
    re.I,
)

_DELETES = re.compile(
    r"\b(?:delete|remove|take down|get rid of|erase|undo)\b(?:(?!\band (?:write|post|comment|add)\b).){0,60}\b(?:comment|post|reply|tweet)\b|\bcomment\b.{0,30}\bstill there\b.{0,30}\b(?:delete|remove)\b",
    re.I | re.S,
)
_COMMENT_SAYS = re.compile(
    r"\b(?:comment|post|reply|tweet)\b\s+(?:that|which|where (?:I|it))?\s*(?:says?|said|wrote|reads?|about|with)\s+(?P<text>.+?)[\s.?!]*$",
    re.I | re.S,
)
COMMENT_PROMPT = """The user wants to delete {which}. Is that comment visible on the screenshot? If it is, reply with only its text, copied from the screenshot. If it is not, or you cannot tell which one it is, reply none."""
_MENU = re.compile(
    r"^\W*(?:action menu|more(?: actions| options)?|options|menu|comment (?:actions|options|menu)|see more|\.\.\.|\u22ee|\u2026)\W*",
    re.I,
)
_DELETE = re.compile(r"^\W*(?:delete|remove)\b", re.I)


# "Find out what his 2025 film is, and then pull it up on YouTube": a question, and then a video.
_THEN_VIDEO = re.compile(
    r"^(?P<question>.{8,}?)[\s,.]+(?:and(?: then)?|then|after that)[\s,]+(?:please )?(?:(?:pull|look|bring) (?:it|that|them) up|(?:find|open|play|watch|show(?: me)?|search(?: for)?|pull up|look up|bring up|put on) (?:it|that|the (?:video|film|movie|song|trailer)))"
    r"(?:\s+(?:and play it))?\s+(?:on|in) youtube\b(?P<rest>.*)$",
    re.I | re.S,
)
TITLE_OF = """Question: {task}
Answer: {said}
What is the title of the film, video, song or thing that the answer names? Reply with only its title, then " | ", then who made it if the question or the answer says so. For example: Night Train | Jane Doe"""
# The page wants to know whether a person is there.
ROBOT_CHECK = re.compile(
    r"\b(?:re|h)?captcha\b|\bnot a robot\b|\b(?:security|robot|bot|human) (?:check|verification|challenge)\b|\bverify (?:that )?(?:you(?:'re| are)|I(?:'m| am)) (?:a )?human\b|\bconfirm you(?:'re| are) (?:a )?human\b",
    re.I,
)
ROBOT_WORDS = "This page wants to check that you are a person. That is yours to do. Do it, then say: go on."


def then_a_video(task: str) -> str:
    """The question before "... and then pull it up on YouTube", else ""."""
    m = _THEN_VIDEO.match(task.strip())
    return (
        m["question"].strip(" ,.") if m and not re.search(r"\w{3,}", m["rest"]) and wants_lookup(m["question"]) else ""
    )


def _on_screen(el: dict, frame: Frame) -> bool:
    x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
    return 0 < x < frame.width and 0 < y < frame.height


# "Research and use websites. What makes a hamburger healthy?" asks for words, said as an order (20 December).
_RESEARCH = re.compile(
    r"^\W*(?:(?:please|can you|could you|would you|i want you to)\s+)*(?:research|look into|read up on|do (?:some |a little )?research)\b",
    re.I,
)


def researched(task: str) -> str:
    """ "page": Google's AI Overview, then websites. "sites": websites alone. "paper" is not made here, but by research_paper.py
    from the same overview and more websites. "" when it is no research, or of something on the screen."""
    ask = research_ask(task)
    return ask.kind if ask is not None and ask.subject and not ask.here and not chat_with(task) else ""


def asks_the_web(task: str) -> bool:
    if page_about(task):
        return True
    if question := then_a_video(task):
        return looks_up(question) and not chat_with(task)
    if researched(task) == "paper" or product_ask(task) is not None:
        return False  # research_paper.py and products.py go there themselves
    if _RESEARCH.match(task) and not chat_with(task) and not carries(task):
        return True
    if sources.wants_several(task) and not chat_with(task) or researched(task) in ("page", "sites"):
        return True
    return (
        (looks_up(task) or carries(task))
        and not chat_with(task)
        and not re.search(r"\b(?:on|in) youtube\b", task, re.I)
    )


def opens_pages(task: str) -> bool:
    """A look-up whose answer is on a page, not in Google's own box."""
    return asks_the_web(task) and (not _QUICK_FACT.search(task) or bool(sources.wants_several(task)))


_A_QUESTION = re.compile(r"^\W*(?:(?:so|and|hey|ok(?:ay)?|tantis|please|can you tell me|tell me)[\s,]+)*(?:what|who|whom|whose|which|when|where|why|how|is|are|was|were|does|do|did|has|have)\b", re.I)


def starts_with_search(task: str) -> bool:
    """... and the way there is a search on the web."""
    task = then_a_video(task) or task
    if points(task):
        return False  # "search for the file you saved": the model has the earlier tasks, and no engine knows what was saved
    if page_about(task):
        return True  # "a website about youtube": the words below are no reason against it
    if not _A_QUESTION.match(task) and (whose_video(task) or hunt_for(task)):
        return False  # "show me a video by Veritasium", "look up a video by Mark Rober": on YouTube (29 December: a search of the web, and an answer)
    return asks_the_web(task) and (wants_lookup(task) or bool(sources.wants_several(task)) or researched(task) in ("page", "sites")) and not _ON_THIS_MAC.search(task) and not page_is_here(task)


def _is_a_name(text: str) -> bool:
    """ "Nora Lind", "Ana de Souza"; not "Nora is coming later", a message among the results."""
    words = re.findall(r"[^\W\d_][\w'\u2019.-]*", re.sub(r"\s+(?:from|at)\s+(?:the\s+)?\w+$|\s*\(.*\)", "", text))
    small = [w for w in words[len(words) == 1 :] if w[0].islower()]
    return 0 < len(words) <= 5 and not re.search(r"[?!:;]|\.\s*$", text) and all(w in {"de", "da", "di", "del", "van", "von", "der", "la", "el", "al", "bin"} for w in small)


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def _field_names(el: dict) -> list[str]:
    return [" ".join(str(el.get(k) or "").split()) for k in ("title", "label", "placeholder", "help")]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.lower())) - {"the", "a", "an"}


# What a video's title may add to the name of the film or song.
_ADDS = set(
    "official full short film movie video music audio lyrics lyric trailer teaser open by from in hd 4k 8k 60fps uhd remastered version complete with and of on at".split()
)


def right_video(seen: str, title: str, maker: str = "") -> bool:
    """Whether a video with the title `seen` is the one called `title`. 20
    December, a test: "The Night Shift | In This Town" was opened as the film
    "Night Shift" of somebody else."""
    want, have = _words(title), _words(seen)
    if not want <= have:
        # One or two letters read wrong, not a title with a word in common.
        return SequenceMatcher(None, " ".join(sorted(want)), " ".join(sorted(have))).ratio() >= 0.85
    more = {w for w in have - want - _ADDS if not w.isdigit()}
    return len(want) > 3 or not more or not maker or bool(_words(maker) & have)


_GOES_THERE = re.compile(
    r"^\W*(?:(?:please|now|okay|ok|can you|could you|i want you to|i want to|let's)[\s,]+)*(?:go|open|show|take|bring|get|navigate|pull up|find)\b",
    re.I,
)
_MORE_TO_DO = re.compile(r"[,;]|[.?!]\s+\w|\b(?:and|then|after|until|solve|do|answer|start|begin|take (?!me))\b", re.I)


def goes_there(task: str, name: str) -> bool:
    """The task is one step to a place, and what was pressed is named after it."""
    return bool(_GOES_THERE.search(task)) and not _MORE_TO_DO.search(task) and bool(stems(name) & stems(task))


def closest_link(controls: list[dict], title: str) -> dict | None:
    """The link with this title. Several results begin with the same name
    ("Jordan Reed - Instagram", "Jordan Reed - IMDb"), so the closest one."""

    def plain(text: str) -> str:
        return " ".join(re.findall(r"[^\W_]+", text.lower()))

    want, best = plain(title), (0.0, None)
    for el in controls:
        if el.get("role") == "AXLink" and _usable(el) and len(name := plain(name_of(el))) > 5:
            # The app's name for the whole link may go on with the address.
            near = max(SequenceMatcher(None, want, name).ratio(), 0.95 if len(want) > 8 and want in name else 0.0)
            best = max(best, (near, el), key=lambda b: b[0])
    return best[1] if best[0] >= 0.75 else None


_NOT_RESULTS = frozenset(
    {
        "AXRadioButton",
        "AXButton",
        "AXTab",
        "AXCheckBox",
        "AXMenuButton",
        "AXPopUpButton",
        "AXTextField",
        "AXSearchField",
        "AXComboBox",
        "AXMenuItem",
    }
)


def not_a_result(controls: list[dict], spot: tuple[int, int]) -> dict | None:
    """The tab, button or field at that spot, when it is not in a link: no
    search result is one. Safari's tabs at the side are buttons."""
    x, y = spot

    def at(el: dict) -> bool:
        return el["x"] <= x <= el["x"] + el["w"] and el["y"] <= y <= el["y"] + el["h"]

    if any(el.get("role") == "AXLink" and at(el) for el in controls):
        return None
    if hit := next((el for el in controls if el.get("role") in _NOT_RESULTS and at(el)), None):
        return hit
    # The results start under the search field's left edge, and the sidebar is to the left of it.
    fields = [
        el
        for el in controls
        if el.get("role") in ("AXTextArea", "AXComboBox", "AXTextField", "AXSearchField")
        and el.get("value")
        and el["w"] > 200
        and el["y"] < 300
        and not re.fullmatch(r"\S+\.\S+", str(el["value"]))
    ]  # not the address bar, which a narrow window centers
    return next((el for el in fields if x < el["x"] - 80), None)


def search_name(task: str, who: str) -> str:
    """The fullest name the task gives them: "Jordan REED" for Jordan, said after "Jordan2"."""
    best = who
    for m in re.finditer(rf"\b{re.escape(who)}((?:\s+[A-Z][\w'-]*){{0,2}})", task):
        cut = []
        for w in m[1].split():
            if w.lower() in _NOT_IN_A_NAME or w.lower().startswith(("imessage", "message", "on")) or _SAYS.match(task, m.start(1) + m[1].index(w)):
                break  # 23 December: "Text Nora Happy Birthday" looked for a Nora Happy Birthday
            cut.append(w)
        if len(cand := " ".join([who, *cut])) > len(best):
            best = cand
    return best


_NOT_IN_A_NAME = {
    "on",
    "in",
    "and",
    "then",
    "to",
    "about",
    "saying",
    "that",
    "imessage",
    "imessages",
    "messages",
    "message",
    "please",
    "the",
    "a",
    "i",
}


# Where a message begins, though it is written with a capital.
_SAYS = re.compile(
    r"(?:happy|merry|hi|hello|hey|hiya|thanks?|congrats|congratulations|welcome|sorry|yes|yeah|yep|no|nope|okay|ok|lol|see|what|what's|when|where"
    r"|who|why|how|how's|are|is|it|it's|i'm|i'll|i've|we|we're|we'll|you|you're|your|my|do|don't|did|can|could|please|call|come|just|let's|get well"
    r"|good (?:morning|night|evening|afternoon|luck|job|bye|to)|goodnight|love (?:you|ya|u|it))\b(?!-)",
    re.I,
)


def deletes_comment(task: str) -> bool:
    """ "Can you delete my comment?" """
    return bool(_DELETES.search(task)) and not page_about(task) and not re.search(
        r"\b(?:files?|folders?|notes?|e-?mails?|all (?:of )?(?:my|the))\b", task, re.I
    )


@dataclass
class Comment:
    text: str  # what it says, as far as known
    stage: str = "look"
    spot: tuple[int, int] = (0, 0)
    screens: int = 0
    tries: int = 0


@dataclass
class Result:
    before: Frame
    title: str = ""
    page: Frame | None = None  # the list of results, read only when its page does not say it
    screens: int = 0
    clicks: int = 0
    back: bool = False
    google: bool = False  # Google's own overview is still to be read
    best: list[str] = field(default_factory=list)  # the results to open, the best first
    tried: list[str] = field(default_factory=list)  # results whose page did not say it
    popups: int = 0  # closed on this page
    escaped: bool = False  # Escape was pressed for one
    closed: list = field(default_factory=list)  # (name, place) clicked to close one
    about: bool = False  # "a website about X": code opens it and says that it is done
    links: list = field(default_factory=list)  # ... and the next ones, should its page be about something else
    known: bool = False  # it is a page that an earlier answer was read from: no search was made
    over: str = ""  # what code said at the end of it


@dataclass
class Video:
    title: str
    maker: str
    said: str  # the answer before it
    stage: str = "results"
    before: Frame | None = None
    screens: int = 0
    tries: int = 0


def _inside(area, x: int, y: int) -> bool:
    return area is None or area[0] <= x < area[0] + area[2] and area[1] <= y < area[1] + area[3]


def _shown(wins: list[list[int]], win: list[int]) -> float:
    """How much of a window is not under the ones in front of it, in pixels."""
    x, y, w, h = win
    front = wins[: wins.index(win)]
    free = sum(
        not any(_inside(r, x + w * (2 * i + 1) // 32, y + h * (2 * j + 1) // 32) for r in front)
        for i in range(16) for j in range(16)
    )  # fmt: skip
    return free / 256 * w * h


def _part(frame: Frame, area) -> tuple[Frame, int, int]:
    """That part of the screen, and where its corner is; all of it without one."""
    part = ex.cut(frame, area) if area is not None else None
    return (part, area[0], area[1]) if part is not None else (frame, 0, 0)


ENOUGH_WORDS = 40  # of a page: fewer are its buttons, or a page that is drawn


class Steps(SheetSteps, FormSteps, ApplySteps, PaperSteps, ProductSteps, SeveralPages, Stages):
    """Part of Brain (loop.py)."""

    _video: Video | None = None

    _result: Result | None = None
    _comment: Comment | None = None
    _new_comment: comments.NewComment | None = None
    _sources: sources.Sources | None = None  # "a few websites": the results that are opened one after the other
    _searched = ""  # the words of the search that code made
    _several_about = None  # the way through the pages of several things (about_several.py)
    about_pages = ()  # (title, address) of what an earlier answer was read from, when the request points to that answer
    _results_said: tuple = ()  # the text of the page of results
    _overview_open = False  # "Show more" was pressed in it
    _page_read = ""  # the text of a result's page that was gone through for a note
    _exam: ex.Exam | None = None
    _problem_shots: list[Frame] = []  # of the one problem that is read off the screen; set anew for each task
    _asks: va.VideoAsk | None = None
    _whole_texts: dict[str, str] = {}  # the beginning of a text, as the app lists it: all of it (both are set anew for each run)
    _whole_tries: dict[str, int] = {}
    document_text = None  # after page_text: what is written in the document of an editor (TextEdit, Notes), "" elsewhere
    page_text = None  # reads all text of the front window, also below the screen: (texts, names of buttons)
    video_question = None  # what the session found the request to be: a question for the open video (server/session.py)
    whole_page = None  # reads the controls of a whole page, also those scrolled away (brain/apply.py)
    page_address = None  # reads the address of the page in front, in a browser
    _page = ""  # that address, as this turn began
    _page_before = ""  # ... and as the turn before began
    _to_channel: pages.ToChannel | None = None
    app_title = None  # the title of the front app's window, as the last reading of its controls found it
    _chat_pick = ("", -1, 0)  # both as loop.py sets them for each run
    _chat_short = False  # nobody has the full name: searched by the first word alone
    _chat_line = ("", 0)
    _chat_tries: list[str] | None = None  # beginnings of the name still to be typed, when nobody is called what was heard
    _chat_people: tuple[str, ...] = ()  # everybody those searches listed
    _chat_query = ""  # what stands in the search field
    heard_names = None  # what the user confirmed of names heard wrong (heard_names.HeardNames), set by the session
    ask_name = None  # told whom "Who do you mean?" is about, set by the session
    SEARCH_S = 0.8  # Messages has shown what it finds by then
    app_windows = None  # the front app's windows on the screen, front first, frame px: [[x, y, w, h], ...]
    _placed = False  # this turn's click is where code looked already
    _measured = False  # this turn's scroll is as far as code wants it, not a small model's guess
    solver = None  # the bigger model, for the questions of an exam
    _landing: Landing | None = None  # where a skip should have gone, until that is checked
    _skip_due: tuple | None = None  # a skip that waits for one step before it: the end of an ad, a look at the bar
    _bar_awake = False  # the pointer woke the video's bar in this task
    _ads_skipped = 0
    last_posted = ""  # what the user had typed into a page before
    exam_left: ex.Exam | None = None  # a run that waits for the user

    def _leads(self) -> bool:
        return (
            not (self.cfg.dry_run or self.cfg.guide) and getattr(self.provider, "brief", False)
            and self.space == NORM1000 and self.eyes is not None and self.table is None
        )  # fmt: skip

    def _fresh_step(self) -> None:
        """This step is not a copy of the last one, even at the same spot: it
        was looked at first. It costs the model no turn."""
        self._screens += 1
        self._clicks.clear()
        self._prev_actions, self._repeat_streak, self._dead_spots = [], 0, []

    async def _whole(self, controls: list[dict]) -> list[dict]:
        """The same list, with the texts that the app cut off at CUT_AT characters in full, where the window's own text
        has them. 22 December: "... a load is placed exactly at the" was all the solver got of a question, and a
        yes-or-no question on a form can mean the opposite without its end."""
        cut = {" ".join(v.split()) for el in controls for k in ("value", "title", "label") if isinstance(v := el.get(k), str) and len(v) >= CUT_AT and el.get("role") not in ("AXTextField", "AXTextArea", "AXComboBox")}
        if not cut or self.page_text is None:
            return controls
        if new := [c for c in cut if self._whole_tries.get(c, 0) < 2 and c not in self._whole_texts]:
            read = None
            with suppress(Exception):
                read = await self.page_text()
            texts = {" ".join(t.split()) for part in read or () for t in part}
            for c in new:
                self._whole_tries[c] = self._whole_tries.get(c, 0) + 1
                fits = {t for t in texts if t.startswith(c)}
                if len(fits) == 1:  # two that begin alike: which is which cannot be told
                    self._whole_texts[c] = fits.pop()
        out = []
        for el in controls:
            full = {k: self._whole_texts[c] for k in ("value", "title", "label") if isinstance(v := el.get(k), str) and len(v) >= CUT_AT and (c := " ".join(v.split())) in self._whole_texts}
            out.append({**el, **full} if full else el)
        return out

    def _click(self, x: int, y: int, frame: Frame, name: str) -> str:
        self._fresh_step()
        self._placed = True
        label = " ".join(re.sub("[\"\u201c\u201d\u201e]", "'", name).split())[:60]  # the parser makes curly quotes straight, and one more would end the name
        return f"click {round(x * 1000 / frame.width)} {round(y * 1000 / frame.height)} {quote(label)}"

    def _seen(self, frame: Frame, area=None) -> tuple[int, int]:
        """(top, bottom) of what a page can show on the screen: a window may end above the bottom of the screen."""
        wins = self._windows()
        r = area or (wins[0] if wins else None)
        if r is None or min(frame.height, r[1] + r[3]) - max(0, r[1]) < 150:
            return 0, frame.height
        return max(0, r[1]), min(frame.height, r[1] + r[3])

    def _shown_now(self) -> Frame | None:
        ring = getattr(self, "ring", None)
        return ring.newest() if ring is not None else None

    def _stride(self, dy: int) -> int:
        """`dy` for a window as tall as the screen, made less for a lower one: 23 December, in a window of two thirds of
        the screen a scroll of 800 went past what had not been read."""
        frame, wins = self._shown_now(), self._windows()
        if frame is None or not wins:
            return dy
        shown = min(min(frame.height, y + h) - max(0, y) for _, y, _, h in wins)
        return dy if shown < 150 else round(dy * min(1.0, shown / (0.85 * frame.height)))

    def _mid_scroll(self, dy: int) -> str:
        """In the middle of the window in front, wherever it is; of the screen when no window is known."""
        frame, wins = self._shown_now(), self._windows()
        if frame is not None and wins:
            x, y, w, h = wins[0]
            left, right, top, bottom = max(0, x), min(frame.width, x + w), max(0, y), min(frame.height, y + h)
            if right - left >= 200 and bottom - top >= 150:
                return f"scroll {round((left + right) * 500 / frame.width)} {round((top + bottom) * 500 / frame.height)} 0 {self._stride(dy)}"
        return f"scroll 500 500 0 {dy}"

    def _scroll(self, dy: int) -> str:
        self._fresh_step()
        self._measured = True
        windows = self._windows()
        if windows and (frame := self.ring.newest()) is not None:  # not beside a window that takes up half of the screen
            x, y, w, h = windows[0]
            left, right = max(0, x), min(frame.width, x + w)
            top, bottom = max(0, y), min(frame.height, y + h)
            if right - left >= 200 and bottom - top >= 150:
                return f"scroll {round((left + right) * 500 / frame.width)} {round((top + 0.55 * (bottom - top)) * 1000 / frame.height)} 0 {dy}"
        return f"scroll 500 550 0 {dy}"

    def _on_view(self, frame: Frame | None) -> tuple[int, int, int, int] | None:
        """The windows of the app, when they leave much of the screen to others: only there a page can change."""
        wins = self._windows()
        if frame is None or not wins:
            return None
        left, top = max(0, min(r[0] for r in wins)), max(0, min(r[1] for r in wins))
        w, h = min(frame.width, max(r[0] + r[2] for r in wins)) - left, min(frame.height, max(r[1] + r[3] for r in wins)) - top
        return (left, top, w, h) if min(w, h) >= 150 and w * h < 0.75 * frame.width * frame.height else None

    def _same_picture(self, a: Frame | None, b: Frame | None) -> bool:
        return same_picture(a, b, self._on_view(b))

    def _same_page(self, a: Frame | None, b: Frame | None) -> bool:
        return same_page(a, b, self._on_view(b))

    async def _new_frame(self, before: Frame, seconds: float, same=None) -> Frame:
        """The newest frame, once it shows something else than `before` did."""
        same = same or self._same_page
        until = time.monotonic() + seconds
        while (f := self.ring.newest()) is not None and (same(before, f) or blank_page(f, self._on_view(f))) and not self._stopping():
            left = until - time.monotonic()
            if left <= 0:
                break
            await self.ring.wait_for(lambda g, seq=f.seq: g.seq > seq, min(left, 1.0))
        return self.ring.newest() or before

    async def _button(
        self, frame: Frame, names: re.Pattern, what: str, avoid: re.Pattern | None = None, strict: bool = False,
        within: tuple[int, int, int, int] | None = None,
    ) -> tuple[int, int, str] | None:  # fmt: skip
        """A button by its name in the app's own list, else as the models see
        it. `strict`: what the model names has to fit too, and be there when
        that spot is read again. With Submit below the screen, it called the
        arrow to the next question the one that submits. `within`: only there."""
        found = []
        controls = await self._controls_now(frame) or []
        for el in controls:
            name = name_of(el)
            if (
                el.get("role") not in TEXT_ROLES
                and _usable(el)
                and names.fullmatch(name)
                and not (avoid and avoid.search(name))
            ):
                x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
                if (
                    0 < x < frame.width
                    and 0 < y < frame.height
                    and _inside(within, x, y)
                    and not covered(el, x, y, controls, frame.height)
                ):
                    found.append((y, x, name))
        if found:
            y, x, name = max(found)  # the one under the question, not one in a bar at the top
            return x, y, name
        look, left, top = _part(frame, within)
        name = await ex.button(self.provider, look, what)
        if not name or avoid and avoid.search(name) or strict and not names.fullmatch(name):
            return None
        spot = await find(self.eyes, f'the button "{name}"' if len(name.split()) < 4 else name, look)
        if spot and strict and not await ex.button_there(self.provider, look, spot, names):
            self._log("exam_no_such_button", name=name, x=spot[0] + left, y=spot[1] + top)
            return None
        return (spot[0] + left, spot[1] + top, name) if spot else None

    # --------------------------------------------------- the page with the facts
    async def _research(self, frame: Frame) -> str:
        """After a search: opens the result that fits and answers from its own
        page. 19 December: "1 win & 1 nomination", from a line under a search
        result; the page itself said 5 wins and 4 nominations."""
        if self._page_answer or not self._leads():
            return ""
        if (about := self._topic()) is not None and (self._result is not None and self._result.about or self._result is None and self._search_is_open()):
            return await self._about_page(frame, about)
        if (
            about is not None  # not from a search that code made
            or not asks_the_web(self.task)
            or not is_browser(self.frontmost_app())
        ):
            return ""
        r = self._result
        if self._sources is not None and r is not None and r.screens >= 0:
            return await self._several()
        if blank_page(frame, self._on_view(frame)) and (r is None or r.screens == 0):
            return ""
        if r is None:
            if not self._search_is_open():
                return ""
            frame = await self._results_loaded(frame)
            r = self._result = Result(frame)
            r.page = frame
            kind = researched(self.task) if self.page_text is not None and not then_a_video(self.task) else ""
            if (n := sources.wants_several(self.task) or 3 * (kind == "sites")) and kind != "page" and self.page_text is not None:
                self._sources = sources.Sources(n)
                return await self._several()
            if kind == "page":
                r.google, self._sources = True, sources.Sources(research_page.WEBSITES, page=True)
                return await self._several()
            r.google = carries(self.task) and self.page_text is not None and opens_pages(self.task)
        if r.google:
            line, text = await self._ai_overview()
            if line:
                return line
            r.google = False
            if text:
                await self._does("Writing the note")
            if said := await noted.note_from(self.provider, self.task, text):
                self._log("research", result="overview", said=True)
                return await self._hand_over(said, "From Google's AI Overview")
            if self._stopping():
                return ""
            frame = r.before = r.page = self.ring.newest() or frame  # the results have come up since
        if r.screens == 0 and not r.clicks and not r.title and not r.back:
            if not opens_pages(self.task):  # the weather: Google says it itself
                said = await self._from_page(frame)
                self._log("research", result="", said=bool(said))
                return await self._hand_over(said) if said else await self._results_answer()
            r.title = await self._pick_result(frame)
            if not r.title:
                return await self._results_answer()
        if r.screens < 0 or self._stopping():
            return ""
        if r.back:  # on the list of results again
            r.back = False
            for _ in range(4):
                if self._same_page(r.page, self.ring.newest()) or self._stopping():
                    break
                last = self.ring.newest().seq
                await self.ring.wait_for(lambda g, seq=last: g.seq > seq, 1.0)
        if (
            r.clicks == 0
            or r.clicks == 1
            and r.screens == 0
            and self._same_page(r.before, await self._new_frame(r.before, 2.5))
        ):
            frame = self.ring.newest() or frame
            spot = None
            controls = await self._controls_now(frame) or []
            if el := closest_link(controls, r.title):
                spot = el["x"] + min(el["w"] // 2, 150), el["y"] + min(el["h"] // 2, 40)
            if (
                spot is None
                and (spot := await find(self.eyes, f'the title of the search result "{r.title}"', frame))
                and not_a_result(controls, spot)
            ):
                # 20 December: the eyes pointed at a tab in Safari's sidebar, and the Filmhub tab came up.
                self._log("research_spot", refused=name_of(not_a_result(controls, spot)))
                spot = None
            if spot is None:
                return await self._results_answer()
            r.clicks += 1
            r.before = frame
            return self._click(*spot, frame, r.title)
        frame = self.ring.newest() or frame
        if self._same_page(r.before, frame) and r.screens == 0:
            return await self._results_answer()  # two clicks, and still the results
        if r.screens == 0 and await self._named(_VIDEO_PAGE):
            # 20 December: a YouTube video was the result it picked, and nothing was read from it. A website instead.
            self._log("research_video", title=r.title)
            return await self._results_answer()
        if line := await self._close_popup(frame, r, looked=False):
            return line
        said = await self._from_page(frame)
        if not said and (line := await self._close_popup(frame, r, looked=True)):
            return line  # then the page is read again
        self._log("research_page", screen=r.screens, found=bool(said))
        if said:
            return await self._hand_over(said)
        r.screens = READ_SCREENS if self._page_read else r.screens + 1  # its whole text was read
        end = (
            r.screens > 1 and getattr(self.ring, "changes", 0) <= self._ran_changes[-1]
        )  # the last scroll moved nothing
        if r.screens < READ_SCREENS and not end:
            return self._scroll(self._stride(READ_SCROLL))
        return await self._results_answer()

    def _topic(self) -> PageAbout | None:
        """What the page is to be about: the names that the session found for "those two", else the words of the request."""
        return PageAbout(" and ".join(self.about_names)) if self.about_names else page_about(self.task)

    async def _only_results(self) -> str:
        """What the page was to be about, when the user asked for one and a search engine's own page is in front."""
        about = self._topic()
        return about.words if about is not None and of_an_engine(await self._read_page()) else ""

    async def _nothing_searched(self) -> str:
        """The search that is still to be made, when something was to be found and a search engine's front page is in front."""
        if not _SEEKS_SOMETHING.search(self.task) or page_is_here(self.task) or not start_page(page := await self._read_page()):
            return ""
        found = finds(self.task)
        return searched_from(page, found[1] if found else search_words(self.task) or self.task)

    def _search_is_open(self) -> bool:
        """The last thing that ran opened a page of results."""
        last = self._ran[-1] if self._ran else None
        return last is not None and last.verb == "open" and is_results(instant_link(last.args["text"].strip()) or "")

    async def _about_page(self, frame: Frame, about) -> str:
        """All of "a website about X" once its search is open. 28 December: the browser was not in front for a moment, so the
        model took over, looked at the picture and said "Done". Code goes on until it has a page, or says why not."""
        r = self._result
        if r is not None and r.over:
            return self._over(r, r.over)
        if r is not None:
            return await (anext(self._several_about, "") if self._several_about is not None else self._about_is_open(r, about))
        r = self._result = Result(frame, about=True)
        if why := await self._browser_shows():
            self._log("about_page", results=-1, why=why)
            return self._over(r, f"I searched for {about.words}, but " + ("the page stays blank" if why == "blank" else "the browser did not come to the front") + ", so I opened no page about it")
        r.page = r.before = await self._results_loaded(self.ring.newest() or frame)
        return await self._open_about(r, about)

    def _over(self, r: Result, said: str) -> str:
        r.screens, r.over = -1, said
        return "" if self._stopping() else f"done {quote(said)}"

    async def _browser_shows(self) -> str:
        """Waits until a browser is in front and its page is drawn. "" then, else what is in the way: "behind" or "blank"."""
        until = time.monotonic() + sources.LOAD_S
        while not self._stopping():
            front, f = is_browser(self.frontmost_app()), self.ring.newest()
            if front and f is not None and not blank_page(f, self._on_view(f)):
                return ""
            if time.monotonic() >= until:
                return "blank" if front else "behind"
            await asyncio.sleep(0.1)
        return ""

    async def _results_in_front(self, exact: bool = False) -> bool:
        """Whether the page in front is the search that was just made, waiting a moment for it. 28 December: Zen lays the field for
        an address over the page before, so that one was still there, a list of results of the user's own on DuckDuckGo, and
        its links were taken for Google's. An address that is not known stops nothing. `exact`: the search before had some of
        the same words."""
        want, until = stems(self._searched), time.monotonic() + sources.LOAD_S
        while not self._stopping():
            at = await self._read_page()
            if not at or not want or (same_search(self._searched, searched_for(at) or "") if exact else want & stems(searched_for(at) or "")):
                return True
            if time.monotonic() >= until:
                return False
            await asyncio.sleep(0.2)
        return False

    async def _result_links(self, site: str = "") -> list:
        links: list = []
        for _ in range(4):  # the links come a moment after the picture
            self._reading = None
            controls = (await self.whole_page(self.ring.newest()) if self.whole_page is not None else None) or await self._controls_now(self.ring.newest()) or []
            usable = [el for el in controls if (url := str(el.get("url") or "")) and not front_page(url) and (not site or from_site(url, site))]
            if (links := sources.result_links(usable)) or self._stopping():
                break
            await asyncio.sleep(0.4)
        return links

    async def _open_about(self, r: Result, about) -> str:
        """ "A website about X": one of the results, by its address. No ad, and no site's front page (about_page.py)."""
        await self._does("Looking through the results")
        if not await self._results_in_front():
            self._log("about_page", results=-1)
            return self._over(r, f"The search for {about.words} did not come up, so I opened no page about it")
        links = await self._result_links(about.site)
        if self._stopping():
            return ""
        want = stems(about.words)
        links = [one for one in links if not want or want & stems(f"{one.title} {one.url}") or sources.bears_out(about.words, one.title, one.url)]
        if not links:  # or none that has a word of it: "a page about X" would not be true
            self._log("about_page", results=0)
            where = f" from {about.site}" if about.site else ""
            return self._over(r, f"The results for {about.words} are open; I found no page{where} among them to open")
        links = rank(await sources.in_order(self.provider, self._question(), links), date.today(), about.words)
        # One that names only a part of it comes last, and the page of that very model first.
        links.sort(key=lambda one: (not sources.bears_out(about.words, one.title, one.url), -sources.says_most(about.words, one.title, one.url)))
        self._log("about_page", results=len(links), site=links[0].host)
        return await self._open_one(r, links)

    async def _open_one(self, r: Result, links: list) -> str:
        best, r.links = links[0], links[1:ABOUT_TRIED]
        r.tried.append(best.url)
        r.title, r.before = best.title, self.ring.newest() or r.page
        await self._does(f"Opening {place(best.url) or best.host}")
        self._fresh_step()
        return f"open {quote(best.url)}"

    async def _about_is_open(self, r: Result, about) -> str:
        """The page that was asked for, once it shows: that was all. 28 December: "Opened a page about ..." was said of a search
        engine's start page. So the page that is in front counts, and when it is about something else, the next one is tried."""
        if self._stopping():
            return ""
        await self._new_frame(r.before, sources.LOAD_S)
        why, tried = await self._browser_shows(), r.tried[-1] if r.tried else ""
        if why == "behind":
            return self._over(r, f"I opened {place(tried) or 'a page'} for {about.words}, but the browser is not in front, so I could not check it")
        at = await self._page_that_opened(r)
        if self._stopping():
            return ""
        about_it = not why and await self._is_about(at, r, about)
        self._log("about_page_open", fits=about_it, known=r.known, left=len(r.links))
        if not about_it and r.links:
            return await self._open_one(r, r.links) if len(r.tried) < ABOUT_TRIED else self._not_about(r, about, at, why)
        if not about_it and r.known:  # the page behind the earlier answer says too little of it: a search after all
            self._result = None
            return await self._search_for(about)
        return self._over(r, f"Opened a page about {about.words}") if about_it else self._not_about(r, about, at, why)

    def _not_about(self, r: Result, about, at: str, why: str = "") -> str:
        if why:
            return self._over(r, f"The page that I opened for {about.words} stays blank: {place(at) or at[:60]}")
        if not at or of_an_engine(at):
            return self._over(r, f"The page that I picked for {about.words} did not open. The results are in the tab before it")
        return self._over(r, f"I found no page that is clearly about {about.words}. The nearest one is open: {place(at) or at[:60]}")

    async def _page_that_opened(self, r: Result) -> str:
        """The address in front once it is no page of results any more; "" when it is not known, that of the results when it stays."""
        until = time.monotonic() + sources.LOAD_S
        while not self._stopping():
            at = await self._read_page()
            if not at or not of_an_engine(at) or time.monotonic() >= until:
                return at or (r.tried[-1] if r.tried else "")
            await asyncio.sleep(0.2)
        return ""

    async def _is_about(self, at: str, r: Result, about) -> bool:
        """By its address and the title that the search gave it; where these do not say it, by the page's own text."""
        opened = r.tried[-1] if r.tried else at
        if not at or of_an_engine(at) or front_page(at) and not front_page(opened):
            return False  # a page that is gone often leads to the site's first page
        same = (urlsplit(at).hostname or "").removeprefix("www.") == (urlsplit(opened).hostname or "").removeprefix("www.")
        if sources.bears_out(about.words, at, r.title if same else ""):
            return True
        read = None
        if self.page_text is not None:
            with suppress(Exception):
                read = await self.page_text()
        # One heading or sentence of it. The window's text has the titles of the other tabs, too, that of the search among them.
        return bool(read) and any(sources.bears_out(about.words, t) for t in read[0][:400] if not re.search(r"\bsearch\b|\u2014 results", t[-40:], re.I))

    async def _all_read(self) -> None:
        """What is written now goes into another window: the tabs that were only opened to be read are closed before that."""
        if (gathered := getattr(self, "gathered", None)) is not None and not self._stopping():
            await gathered()

    async def _several(self) -> str:
        """Several of the results, each on its own page, and what each one says (sources.py)."""
        s, r = self._sources, self._result
        if s.page and r.google:
            line, s.overview = await self._ai_overview()
            if line:
                return line
            r.google = False
            self._log("research_overview", letters=len(s.overview))
        if s.now is None and not s.opened:
            await self._does("Looking through the results")
            for _ in range(4):  # the links come a moment after the picture
                self._reading = None
                controls = (await self.whole_page(self.ring.newest()) if self.whole_page is not None else None) or await self._controls_now(self.ring.newest()) or []
                s.left = sources.result_links(controls)
                if len(s.left) >= s.want or self._stopping():
                    break
                await asyncio.sleep(0.4)
            s.every = list(s.left)
            s.left = rank(await sources.in_order(self.provider, self._question(), s.left), date.today(), self._searched or self._question())
            s.before = set(((await self.page_text()) or [()])[0])
            self._log("sources", want=s.want, results=len(s.left))
        elif s.now is not None:
            await self._does(f"Reading {place(s.now.url) or s.now.host}")
            texts = await self._text_of_page(s.now)
            if self._stopping():
                return ""
            s.before |= set(texts)
            subject, s.now.texts = self._searched or self._question(), texts
            if s.page:  # nothing is copied from it: its text is worked through at the end
                s.found += [s.now] if noted.substance(texts, subject) else []
                self._log("source", site=s.now.host, letters=sum(map(len, texts)), quotes=0)
                texts = []
            s.now.quotes = [] if s.page else await sources.quotes_of(self.provider, self._question(), subject, s.now, texts) if texts else []
            if not texts and not s.page and not blank_page(frame := self.ring.newest()) and (said := await answer_from_page(self.provider, frame, self._question())):
                s.now.quotes, s.now.copied = [said[:400]], False  # it hides its text: as the picture shows it
            if not s.page:
                self._log("source", site=s.now.host, letters=sum(map(len, texts)), quotes=len(s.now.quotes))
            if s.now.quotes:
                s.found.append(s.now)
            s.now = None
        if self._stopping():
            return ""
        late = self.clock.now() - self._started > self.cfg.max_seconds - (research_page.ROOM_S * 0.6 if s.page else 30)
        if len(s.found) < s.want and s.left and s.opened < s.want + sources.SPARE and not late:
            s.now, s.opened = s.left.pop(0), s.opened + 1
            await self._does(f"Reading {place(s.now.url) or s.now.host}")
            self._fresh_step()
            return f"open {quote(s.now.url)}"
        if s.page and (written := await self._detailed(s)):
            return written
        if self._stopping():
            return ""
        if s.page and s.found:  # nothing came of the page: at least what the websites say
            s.page = False
            for one in s.found:
                one.quotes = await sources.quotes_of(self.provider, self._question(), self._searched or self._question(), one, one.texts)
            s.found = [one for one in s.found if one.quotes]
        if not s.found:
            self._sources = None  # what the page of results said itself, or what the model knows, and that it is that
            r.title = ""
            return await self._results_answer()
        await self._does("Writing the note" if carries(self.task) else "Writing the summary")
        await self._answers_only()
        said = await sources.written_up(self.provider, self._searched or self._question(), s.found, s.every)
        self._page_answer, r.screens = said, -1
        told = f"{len(s.found)} websites" if len(s.found) > 1 else "one website"
        if not carries(self.task):
            return f'answer {quote(said)}\ndone "answered"'
        if getattr(self.gate, "confirmations", True):
            said = said.replace("\n- ", "; ").replace("\n", "; ")  # a line break counts as Return, which asks first
        await self._all_read()
        self._fresh_step()
        return "\n".join(['open "Notes"', "press cmd+n", *type_lines(said), f"done {quote(f'Saved in a new note, with quotes from {told}')}"])

    async def _detailed(self, s: sources.Sources) -> str:
        """ "Research ...": a good page of detail from Google's AI Overview and the websites that were read (research_page.py).
        "" when there is too little for one."""
        subject, today, ask = self._searched or self._question(), date.today(), research_ask(self.task)
        read = [(one.host, one.title, published(one.texts, today, one.url), one.texts) for one in s.found]
        known = [*s.found, *(one for one in s.every if one not in s.found)]
        into = (ask.into if ask else "") or ("Notes" if carries(self.task) else "")
        if not into and s.found:
            await self._answers_only()
        room = max(20.0, min(research_page.ROOM_S, self.cfg.max_seconds - (self.clock.now() - self._started) - 15))
        page = await research_page.write_page(self.provider, subject, s.overview, read, today, self._stopping, room, known=known, says=self._does)
        self._log("research_page_written", words=page.words if page else 0, calls=page.calls if page else 0, took=page.took if page else 0, sites=len(read), overview=bool(s.overview))
        if page is None:
            return ""
        self._page_answer, self._result.screens = page.text, -1
        if not into:
            return f'answer {quote(va.short(page.text, 3900))}\ndone "answered"'
        since = " and ".join([*["Google's AI Overview"] * bool(s.overview), *[f"{len(read)} website" + "s" * (len(read) > 1)] * bool(read)])
        docs = destination.google_docs(self)
        to = destination.choose(into, docs is not None)
        await self._all_read()
        other, failed = to.instead, ""
        if to.name == destination.DOCS:
            await self._does("Putting it into Google Docs")
            try:  # first: whatever happens to the paste, the text is there
                path = research_paper._new_file(page, Path.home() / "Documents")
            except (OSError, research_paper.PaperError):
                path = None
            why = await docs.fill(page.html(), self._stopping)
            if self._stopping():
                return ""
            if not why:
                also = f", and saved in Documents as \u201c{path.name}\u201d" if path else ""
                return f"done {quote(f'It is in a new Google Docs document in your Google account{also}: {page.words} words, from {since}.{other}')}"
            failed = why if destination.asked_for_docs(into) else ""  # it was asked for by name: why not comes first
            to, other = destination.choose(into), (other if failed else f"{other} {why}") + (f" It is also in Documents as \u201c{path.name}\u201d." if path else "")
        app, note = to.name, to.name == destination.NOTES
        self._fresh_step()
        told = f"{failed} " * bool(failed) + f"Saved in a new {'note' if note else to.short + ' document'}: {page.words} words, from {since}" + (f".{other}" if other else "")
        return "\n".join([f"open {quote(app)}", *["wait 2500"] * (not note), "press cmd+n", *["wait 1000"] * (not note), *page.lines(getattr(self.gate, "confirmations", True)), f"done {quote(told)}"])

    async def _text_of_page(self, source: sources.Source) -> list[str]:
        """The text of the page that was just opened, once it is there and has stopped growing; [] when it shows none."""
        until, last = time.monotonic() + sources.LOAD_S, 0
        while not self._stopping():
            at = await self._read_page() if self.page_address is not None else source.url
            # A site may send the browser on to another address of its own; it is the page of results no more.
            if at and not is_results(at):
                read = await self.page_text()
                texts = [t for t in read[0] if t not in self._sources.before] if read else []
                size = sum(map(len, texts))
                if size >= sources.LEAST_TEXT and size <= 1.1 * last:
                    return texts
                last = size
            if time.monotonic() >= until:
                return texts if last >= sources.LEAST_TEXT else []
            await asyncio.sleep(0.5)
        return []

    def _earlier(self) -> str:
        # "Those classes" are in the answer before, when this follows up on it.
        return next((h for h in self.hints if "Earlier tasks" in h), "") if FOLLOWS_UP in self.hints else ""

    async def _answers_only(self) -> None:
        """What is written now is the end of the task: not a note that has to be typed, nor a question before a video."""
        if not carries(self.task) and not then_a_video(self.task):
            await self._hands_off()

    async def _results_answer(self) -> str:
        """The page did not open, or does not say it: another one, else what
        the results said, else the truth. Left to the 4B, it made a film up."""
        r = self._result
        if self._stopping():
            return ""
        if opens_pages(self.task) and r.title and len(r.tried) + 1 < RESULTS_TRIED:
            r.tried.append(r.title)
            r.title = await self._pick_result(r.page)
            if r.title:
                moved = r.clicks > 0 and not self._same_page(r.page, self.ring.newest())
                r.clicks = r.screens = 0
                if moved:
                    r.back = True
                    self._fresh_step()
                    return "press cmd+["
                return await self._research(self.ring.newest())
        r.screens = -1
        said = ""
        if opens_pages(self.task):
            # 26 December: a picture of the results was copied into a note, and that was Google's row of filters.
            if carries(self.task) and self._results_said:
                said = await noted.note_from(self.provider, self.task, noted.substance([*self._results_said], self._searched))
            else:
                said = await self._from_page(r.page)
        # Prices, models, hours and the like are never given from memory (from_memory.py).
        refused = not said and not carries(self.task) and from_memory.looked_up(self.task)
        if not said and not carries(self.task) and not refused and not self._stopping():
            # 20 December: "research about hamburgers and then give me a summary" ended with nothing.
            # What the model knows, and that it is that.
            await self._does("Working out the answer")
            await self._answers_only()
            known = _or_nothing(
                await _ask(self.provider, KNOWN_PROMPT.format(task=self._question()), None, 320, 30.0, lines=True), 1200
            )
            known = from_memory.without_notes(known)
            refused = bool(from_memory.unread(known, " ".join([self.task, self._page_read, *self._results_said])))
            if known and not refused:
                return f'answer {quote(known + chr(10) + KNOWN_NOTE)}\ndone "answered"'
        if not said:
            where = ", ".join(dict.fromkeys(t for t in (*r.tried, r.title) if t))
            if refused:
                return f'answer {quote("I looked it up" + (f" ({where})" if where else "") + ", but " + NOT_READ)}\ndone "answered"'
            return f'answer {quote("I looked it up" + (f" ({where})" if where else "") + ", but did not find " + ("anything there for a note, so I wrote none." if carries(self.task) else "the answer there."))}\ndone "answered"'
        return await self._hand_over(said, "From the search results; I did not find it on the page itself.")

    async def _close_popup(self, frame: Frame, r: Result, looked: bool) -> str:
        """A pop-up over the page, closed: 20 December, a newsletter sign-up hid the
        Harvard Health article, and the 4B scrolled under it and gave up. `looked`:
        the page said nothing, so the picture is asked whether one covers it."""
        if r.popups >= POPUPS or self._stopping() or looked and r.screens >= POPUP_SCREENS:
            return ""  # one that comes later while scrolling is rare; a look costs about 3 s
        frame = self.ring.newest() or frame
        usable = [
            el
            for el in await self._controls_now(frame) or []
            if el.get("role") not in TEXT_ROLES and _usable(el) and _on_screen(el, frame)
        ]
        boxed = [el for el in usable if el.get("layer") == "dialog"]
        if not boxed and not (
            looked and await covered_by_popup(self.eyes or self.provider, frame)
        ):  # the eyes: 31 of 34 in 1 s, the 4B 28 in 2 s
            return ""
        r.popups += 1
        closes = [el for el in boxed if CLOSES.fullmatch(name_of(el)) or CLOSES_IN_BOX.fullmatch(name_of(el))] or [
            el for el in usable if CLOSES.fullmatch(name_of(el))
        ]
        closes.sort(key=lambda el: (el.get("layer") != "dialog", not _CLOSE_FIRST.fullmatch(name_of(el))))
        self._log("popup", boxed=len(boxed), close=name_of(closes[0]) if closes else "")
        if closes:
            el = closes[0]
            if (spot := (name_of(el), el["x"] // 20, el["y"] // 20)) in r.closed:
                r.popups = POPUPS  # the same one again: it closed nothing, so it was part of the page
                return ""
            r.closed.append(spot)
            return self._click(el["x"] + el["w"] // 2, el["y"] + el["h"] // 2, frame, name_of(el) or "Close")
        if not boxed and self.eyes is not None and (spot := await find(self.eyes, POPUP_CLOSE, frame)):
            return self._click(*spot, frame, "the pop-up's close button")
        if r.escaped:
            r.popups = POPUPS  # Escape did nothing before: a wall, not a pop-up
            return ""
        r.escaped = True
        self._fresh_step()
        return "press escape"

    async def _results_loaded(self, frame: Frame) -> Frame:
        """The page of results once it is there, not the page before it."""
        since = self._ran_changes[-1] if self._ran_changes else 0
        for _ in range(RESULTS_WAIT):
            newest = self.ring.newest() or frame
            if getattr(self.ring, "changes", since + 1) > since and not blank_page(newest) or self._stopping():
                return newest
            await self.ring.wait_for(lambda g, seq=newest.seq: g.seq > seq, 1.0)
        return self.ring.newest() or frame

    async def _pick_result(self, frame: Frame) -> str:
        """The best one, and the next best when its page did not say it."""
        r = self._result
        if not r.best:
            await self._does("Looking through the results")
            said = await _ask(self.provider, RESULT_PROMPT.format(task=self._question()), frame, 90, lines=True)
            titles = [_or_nothing(re.sub(r"^\s*(?:\d[.)]|[-*])\s*", "", line), 160) for line in said.splitlines()]
            # 27 December: it gave the search's own address as the title, and no real result was ever tried.
            named = [t for t in titles if t and not _AN_ADDRESS.search(t)]
            if not named and any(titles):
                named = [s.title for s in sources.result_links(await self._controls_now(frame) or [])]
            r.best = list(dict.fromkeys(named))[:RESULTS_TRIED]
            self._log("research", result="; ".join(r.best))
        return r.best[len(r.tried)] if len(r.best) > len(r.tried) else ""

    async def _search_first(self, turn: int) -> str:
        """The search itself. Left to choose, the 4B opened an address on IMDb
        that it had made up, with somebody else's page behind it."""
        if turn != 1 or not self._leads() or not (self.about_names or starts_with_search(self.task)):
            return ""
        if len(self.about_names) > 1:  # "those two watches"
            r = self._result = Result(self.ring.newest(), about=True)
            self._several_about = self._pages_for(r, list(self.about_names))
            return await anext(self._several_about, "")
        if about := self._topic():  # its own words, so no model is asked
            for title, url in self.about_pages:  # "... the one you recommended": the page that this was read from
                if url.startswith("https://") and not of_an_engine(url) and not front_page(url) and (not about.site or from_site(url, about.site)) and sources.bears_out(about.words, title, url):
                    r = self._result = Result(self.ring.newest(), about=True, known=True)
                    return await self._open_one(r, [sources.Source(title, url)])
            return await self._search_for(about)
        ask = research_ask(self.task) if researched(self.task) and not then_a_video(self.task) else None
        await self._does("Working out what to search for")
        words = ask.subject if ask and len(ask.subject.split()) <= 14 else await _ask(self.provider, SEARCH_PROMPT.format(task=self._question()), None, 30)
        words = _or_nothing(words.replace('"', ""), 120)
        said = {w for w in re.findall(r"[a-z0-9]+", self.task.lower())}
        if not words or len(words.split()) > 14 or not said & set(re.findall(r"[a-z0-9]+", words.lower())):
            return ""
        if sources.wants_several(self.task) or _RESEARCH.match(self.task) or researched(self.task):
            words = sources.subject_only(words)
        self._searched, more = words, better_query(words, date.today()) if sources.wants_several(self.task) or _RESEARCH.match(self.task) or researched(self.task) else ""
        await self._does(f"Searching {search_engine.name_for(self)} for {words}")
        self._fresh_step()
        return f"open {quote(google_search(f'{words} {more}'.strip()))}"

    async def _search_for(self, about) -> str:
        words = f"{re.sub(r'^(?:the|a|an) ', '', about.words, flags=re.I)} {about.site}".strip()
        more = better_query(words, date.today()) if re.search(r"\b(?:new|newest|latest)\b", words, re.I) else ""
        self._searched = words
        await self._does(f"Searching {search_engine.name_for(self)} for {words}")
        self._fresh_step()
        return f"open {quote(google_search(f'{words} {more}'.strip()))}"

    def _question(self) -> str:
        return " ".join((then_a_video(self.task) or self.task).split())[:400]

    async def _from_page(self, frame: Frame) -> str:
        """The answer, or the note, as this page gives it; "" when it does not."""
        await self._does("Reading the page")
        if not carries(self.task):
            return await answer_from_page(self.provider, frame, self._question(), self._earlier())
        if text := await self._page_sentences():
            self._page_read = text
            await self._does("Writing the note")
            return await noted.note_from(self.provider, self.task, text)
        said = await _ask(
            self.provider, NOTE_PROMPT.format(task=" ".join(self.task.split())[:400]), frame, 260, 20.0, lines=True
        )
        said = re.sub(r"\n{2,}", "\n", said.strip().strip('"`').replace("*", ""))
        rows = [row for row in said.splitlines() if re.match(r"\s*-", row)]
        facts = [row for row in rows if ":" in row or len(re.findall(r"[^\W\d_]{2,}", row)) >= 3]
        return "" if not facts or 2 * len(facts) < len(rows) or re.search(r"^\W*none\W*$", said, re.M | re.I) else said[:1200]

    async def _ai_overview(self) -> tuple[str, str]:
        """On Google's page of results: a line to run first, after which this is called again, or its AI Overview without
        buttons and source names, "" when none comes. The first line unfolds it ("Show more")."""
        google = engine_of(self._ran[-1].args["text"] if self._ran and self._ran[-1].verb == "open" else "") in ("", "google")
        await self._does("Reading Google's answer" if google else "Reading the results")
        # 29 December: the second search of a report was read 0.1 s after it was opened, with the page before it still in front:
        # its links to other sites were read as sources.
        await self._results_in_front(exact=True)
        text = await self._overview_text(google)
        frame = self.ring.newest()
        if text and not self._overview_open and frame is not None and not self._stopping():
            self._overview_open, self._reading = True, None
            if spot := noted.show_more([el for el in await self._controls_now(frame) or [] if _usable(el)], frame.height):
                return self._click(*spot, frame, "Show more"), ""
        return "", text

    async def _overview_text(self, google: bool = True) -> str:
        """The overview once it has stopped growing. All text of the page is kept in `_results_said`. Another engine than Google has
        none: only the text is kept, and nothing is waited for."""
        began, last = time.monotonic(), ""
        there = 0.0  # since when the results have been there
        while not self._stopping():
            read = await self.page_text()
            texts = list(read[0]) if read else []
            now, passed = noted.overview(texts) if google else "", time.monotonic() - began
            self._results_said = tuple(texts)
            there = there or (passed if sum(map(len, texts)) >= sources.LEAST_TEXT else 0.0)
            if now and now == last or passed > noted.OVERVIEW_S:
                return now
            if not now and there and (not google or passed - there > noted.NO_OVERVIEW_S and not noted.is_coming(texts)):
                break
            last = now
            await asyncio.sleep(0.7)
        return ""

    async def _page_sentences(self, most: int = 0) -> str:
        """What the page in front says of the subject, in whole sentences and without its menus, once it is there; "" when it
        does not let its text be read. What the page of results said before is left out."""
        if self.page_text is None:
            return ""
        until, last, before = time.monotonic() + sources.LOAD_S, "", set(self._results_said)
        while not self._stopping():
            read = await self.page_text()
            now = noted.substance([t for t in read[0] if t not in before], self._searched, most) if read else ""
            if now and now == last or time.monotonic() > until:
                return now
            last = now
            await asyncio.sleep(0.5)
        return ""

    async def _hand_over(self, said: str, but: str = "") -> str:
        """To the user, into the new note they asked for, or on to YouTube."""
        self._page_answer, self._result.screens = said, -1
        if then_a_video(self.task):
            await self._does("Working out which video it is")
            named = _or_nothing(
                await _ask(self.provider, TITLE_OF.format(task=self._question(), said=said), None, 40), 120
            )
            title, _, maker = (p.strip(" \"'“”.") for p in named.partition("|"))
            if not title:
                return f'answer {quote(said)}\ndone "answered"'
            maker = "" if maker.lower() in ("none", "unknown") else maker
            self._video = Video(title, maker, said, before=self.ring.newest())
            self._fresh_step()
            return f"open {quote(topic_search(f'{title} {maker}'.strip()))}"
        if not carries(self.task):
            return f'answer {quote(f"{said} ({but})" if but else said)}\ndone "answered"'
        if getattr(self.gate, "confirmations", True):
            said = said.replace("\n- ", "; ").replace("\n", "; ")  # a line break counts as Return, which asks first
        await self._all_read()
        self._fresh_step()
        text = said + ("\n" if "\n" in said else " ") * bool(but) + f"({but})" * bool(but)
        return "\n".join(['open "Notes"', "press cmd+n", *type_lines(text), 'done "Saved in a new note"'])

    async def _open_site(self, frame: Frame, turn: int) -> str:
        """ "Open boiler exams on Safari": the site, in that browser, and done once
        it shows. 20 December: the model searched for it, clicked a result and
        looked twice more; 21 s for what takes 2."""
        if self._site is not None:
            host, before = self._site
            self._site = None
            await self._does(f"Opening {place(host)}")
            now = await self._new_frame(before, 6.0)
            if self._same_page(before, now) or self._stopping():
                return ""  # the model looks
            return f"done {quote(f'Opened {host}')}"
        if turn != 1 or not self._leads() or not (m := _OPEN_ON.fullmatch(self.task)):
            return ""
        from .loop import BROWSERS  # noqa: PLC0415 (loop imports this module)

        if m["browser"].lower() not in BROWSERS or not (link := website(m["name"])):
            return ""
        self._site = (link.split("://", 1)[-1].removeprefix("www.").rstrip("/"), self.ring.newest() or frame)
        await self._does(f"Opening {place(link)}")
        self._fresh_step()
        return f"open {quote(link)}"

    async def _find_chat(self, frame: Frame) -> str:
        """The person's conversation in Messages, by its search field: their
        name typed, the top conversation clicked. A group's name works too.
        20 December: "send a message to Jordan Reed" opened Messages ten times
        and never found him in the list. A message held back for them is sent
        once theirs is seen open."""
        who = chat_with(self.task)
        if not who or not self._leads() or self._stopping():
            return ""
        app = self.frontmost_app() or ""
        if is_browser(app):
            if may_need_facts(self.task) and not asks_us(self.task):
                self._facts_frame = frame  # the page with the facts, for the message
            return ""
        if app != "Messages" or self._chat_find == "over":
            return ""
        if self._chat_find == "written":
            return await self._send_written(who)
        if self._chat_find == "picked" and len(self._ran) <= self._chat_pick[1]:
            # 22 December: the results had come up after the picture that the click was made for, so the app
            # refused it. The message was typed all the same, into the search field. At the same spot it runs now.
            self._chat_clicked = False
            self.feedback = [f for f in self.feedback if "the screen moved while" not in f and not f.startswith("You clicked ")]
            self._log("chat_click_refused", who=who, clicks=self._chat_pick[2])
            if self._chat_pick[2] >= CHAT_CLICKS:
                return self._not_sent(f"I could not open the conversation with {who}, so I sent nothing.")
            self._chat_find = "typed"
            return await self._search_chat(frame, who)
        if self._chat_clicked:
            await self._does("Opening the chat")
            held = self._held_message
            await self._check_chat(self.ring.newest() or frame)
            if not self._in_chat:
                self._chat_find = "over"  # the model goes on, told what is open
                return ""
            line = held
        elif self._in_chat:
            line = self._held_message
            self._held_message = ""
        else:
            return await self._search_chat(frame, who)
        if not line or self._chat_find == "sent":
            return ""
        self.feedback = [f for f in self.feedback if line not in f]
        self._chat_line = line, 0
        return await self._write_message(frame)

    async def _write_message(self, frame: Frame) -> str:
        """The message into its field, not sent yet."""
        await self._does("Writing the message")
        line, times = self._chat_line
        self._chat_find, self._chat_line = "written", (line, times + 1)
        field = await self._app_field(_MESSAGE_FIELD)
        before = await self._message_field_holds()
        if _ATTACHED in before:  # it would go with the message
            return self._not_sent(f"Something is attached in the message field already, so I wrote nothing to {chat_with(self.task)}.")
        self._field_was_empty = not before.strip()
        start = self._click(*field[:2], self.ring.newest() or frame, "the message field") + "\n" if field else ""
        self._fresh_step()
        return f"{start}{line}"

    async def _send_written(self, who: str) -> str:
        """Return, unless the message stands in the search field. 22 December: it did, and "Message sent" was said."""
        await self._does("Sending the message")
        line, times = self._chat_line
        cmd = parse_line(line)
        text = str(getattr(cmd, "args", {}).get("text", ""))
        where = await self._until(lambda: self._written_in(text), 1.5) if text.strip() else None
        self._log("message_written", where=where or "unknown", times=times)
        if where == "search":
            field = await self._app_field(_SEARCH_FIELD)
            clear = self._click(*field, self.ring.newest(), "Search") + "\npress cmd+a\npress delete\n" if field else ""
            if times < 2 and field:
                return clear + await self._write_message(self.ring.newest())
            return clear + self._not_sent(f"The message for {who} did not go into its field, so I sent nothing.")
        if where != "message":
            # 23 December: Return was pressed all the same, and "Message sent" was said of what nobody had seen.
            why = "other words stand in the message field too" if where == "more" else "I cannot see it in the message field"
            return self._not_sent(f"I wrote the message for {who}, but {why}, so I did not send it. Please look at it.")
        self._chat_find = "sent"
        self._fresh_step()
        return f"press return\ndone {quote(f'Message sent to {self._chat_pick[0] or who}')}"

    def _not_sent(self, why: str) -> str:
        """Said, and the run ends with it: the model is not to send it after all."""
        self._chat_find, self._held_message, self._in_chat = "over", "", False
        return f"say {quote(why)}"

    async def _message_field_holds(self) -> str:
        frame = self.ring.newest()
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        for el in controls:
            if el.get("role") in FIELD_ROLES and any(_MESSAGE_FIELD.fullmatch(n) for n in _field_names(el)):
                value = str(el.get("value") or "")
                return "" if " ".join(value.split()) in _field_names(el) else value  # an empty one may read as its placeholder
        return ""

    def _drawn_as_preview(self, value: str, text: str) -> bool:
        """The message with its closing link drawn as a preview: the field was empty before, and holds the words
        exactly and one thing attached, which can then only be that link (28 December)."""
        if not (link := _LINK_END.search(text)) or not self._field_was_empty:
            return False
        if value.count(_ATTACHED) != 1 or len(value) >= CUT_AT:
            return False
        return "".join(value.replace(_ATTACHED, "").split()) == "".join(text[: link.start()].split())

    async def _written_in(self, text: str) -> str | None:
        """Which field has the text: "message" or "search"; "more" when the message field has other words as well (a
        draft of the user's); None when neither shows it."""
        frame = self.ring.newest()
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        want, found = _letters(text) or "".join(text.split()), set()  # only a smiley: as it is
        for el in controls:
            value = str(el.get("value") or "")
            has = _letters(value) if _letters(text) else "".join(value.split())
            if el.get("role") not in FIELD_ROLES:
                continue
            names = _field_names(el)
            if any(_MESSAGE_FIELD.fullmatch(n) for n in names) and self._drawn_as_preview(value, text):
                found.add("message")
                continue
            if not has:
                continue
            if any(_MESSAGE_FIELD.fullmatch(n) for n in names):
                if has == want or len(value) >= CUT_AT and want.startswith(has):
                    found.add("message")
                elif want[:60] in has:
                    found.add("more")
            elif want[:60] in has and any(_SEARCH_FIELD.fullmatch(n) for n in names):
                found.add("search")
        return next((k for k in ("message", "more", "search") if k in found), None)

    async def _chat_title(self, who: str, seconds: float = 0.0) -> str:
        """The title of Messages' window, which is the open conversation's name; "" when the app does not tell it.
        A moment is left for the click to change it."""
        if self.app_title is None or self.frontmost_app() != "Messages" or self.controls is None:
            return ""

        async def theirs():
            if (now := self.ring.newest()) is not None:
                await self.controls(now)
            return is_their_chat(who, self.app_title() or "")

        await self._until(theirs, seconds)
        title = " ".join((self.app_title() or "").split())
        return "" if title == "Messages" else title

    async def _search_chat(self, frame: Frame, who: str) -> str:
        await self._does("Looking for the chat")
        full = search_name(self.task, who)
        name = who if self._chat_short else full
        if self._chat_find == "":
            if (
                may_need_facts(self.task)
                and not asks_us(self.task)
                and not self._held_message
                and self._facts_frame is not None
            ):
                await self._does("Writing the message")
                said = _or_nothing(
                    await _ask(
                        self.provider, MESSAGE_PROMPT.format(task=self._question(), who=who), self._facts_frame, 160
                    ),
                    700,
                )
                self._log("message_facts", who=who, said=bool(said))
                if said:
                    self._held_message = f"type {quote(' '.join(said.split()))}"
                await self._does("Looking for the chat")
            if not self._chat_short and not is_group(full) and await self._lists_chats():
                # The user said before who that is, or the list on the left has somebody who sounds just like it.
                real = self.heard_names.known(full) if self.heard_names is not None else ""
                real = real or heard_names.best(full, await self._listed_people()).sure
                if real and self._means(full, real):
                    full = real
                if len(heard_names.words_of(full)) > 1:
                    # One word finds them, also when the other was heard wrong (28 December). And a space typed right after
                    # the click on the field would be asked about: it presses whatever has the focus.
                    self._chat_tries = heard_names.beginnings(full, whole=bool(real))
                    return await self._type_search(self._chat_tries.pop(0), frame)
            return await self._type_search(name, frame)
        if self._chat_find == "typed":
            self._chat_find = "picked"
            ran, clicks = len(self._ran), self._chat_pick[2] + 1
            if self._chat_tries is not None:
                return await self._nearest_chat(full, who, frame, ran, clicks)
            seen = await self._shown_by_search(lambda: self._chats_for(name))
            if seen:  # the rest of the list may be a moment behind
                await asyncio.sleep(0.3)
                seen = await self._chats_for(name) or seen
            # "Text Nora Smith Dinner Is Ready": Nora Smith is in the list, and no Nora Jones will do.
            hits = [c for c in seen if " " in c[2] and f"{full} ".lower().startswith(f"{c[2]} ".lower())] if self._chat_short else seen
            if len(hits) == 1:
                self._chat_pick = hits[0][2], ran, clicks
                if self.heard_names is not None:
                    self.heard_names.found(hits[0][2])
                return self._click(*hits[0][:2], self.ring.newest() or frame, name)
            if hits:
                self._asks_who(full, [c[2] for c in hits[:4]])
                return self._not_sent(f"There are several: {' | '.join(c[2] for c in hits[:4])}. I sent nothing. Which one do you mean?")
            if groups := await self._groups_with(name):
                return self._not_sent(f"I found no conversation with only {full}, just {' | '.join(groups[:3])}. I sent nothing. Which one do you mean?")
            if is_group(name) and await self._lists_chats():
                return self._not_sent(f"I found no conversation with {'both ' if name.lower().split().count('and') == 1 and ',' not in name else ''}{name}, so I sent nothing.")
            near = [c[2] for c in seen] or await self._longer_names(name)
            if not near and full == who and not is_group(name) and await self._lists_chats():
                self._chat_tries = heard_names.beginnings(full)
                return await self._nearest_chat(full, who, frame, ran, clicks)
            if near:
                self._asks_who(full, near[:4])
                return self._not_sent(f"I found no conversation with {full}, only {' | '.join(near[:4])}. I sent nothing. Who do you mean?")
            if self._chat_short:
                return self._not_sent(f"I found no conversation with {full}, so I sent nothing.")
            if full != who and not is_group(name) and await self._lists_chats():
                # Nobody is called that: the second word may belong to the message, or they are in there by another name.
                self._chat_short, self._chat_find = True, ""
                return await self._search_chat(frame, who)
            self._chat_pick = "", ran, clicks
            if spot := await find(
                self.eyes,
                f'the first conversation under "Conversations" in the search results: {name}' + ("" if is_group(name) else ", alone and not in a group"),
                self.ring.newest() or frame,
            ):
                return self._click(*spot, self.ring.newest() or frame, name)
        self._chat_find = "over"
        return ""

    async def _type_search(self, name: str, frame: Frame) -> str:
        self._chat_find, self._chat_query = "typed", name
        if field := await self._app_field(_SEARCH_FIELD):
            go = self._click(*field[:2], self.ring.newest() or frame, "Search")
        else:
            self._fresh_step()
            go = "press cmd+f"
        return f"{go}\npress cmd+a\ntype {quote(name)}"

    async def _shown_by_search(self, look) -> list:
        """What `look` finds in the results; nothing once they have come to rest without it. No picture is looked at."""
        start = still = time.monotonic()
        last = None
        while not self._stopping():
            if found := await look():
                return found
            frame = self.ring.newest()
            now = [(el.get("role"), name_of(el), el.get("y")) for el in (await self.controls(frame) if self.controls is not None and frame is not None else None) or []]
            t = time.monotonic()
            if now != last:
                last, still = now, t
            if t - start >= (self.SEARCH_S if now and t - still >= self.SEARCH_S / 3 else self.SEARCH_S * 4):
                return []
            await asyncio.sleep(min(0.12, self.SEARCH_S))
        return []

    async def _listed_people(self, results: bool = False) -> list[str]:
        """The names in Messages' window as it lists them: a row of its list may read "Nora Lind, See you then, 10:42"."""
        return [c[2] for c in await self._people(results)]

    async def _people(self, results: bool = True) -> list[tuple[int, int, str]]:
        frame = self.ring.newest()
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        if results:
            controls = [el for el in controls if el.get("layer") == "popover"] or controls
        found = []
        for el in controls:
            if el.get("role") in FIELD_ROLES or el.get("id") == "CKBalloonTextView":
                continue
            seen = " ".join(name_of(el).split())
            row = seen.split(",")[0].strip()
            for name in (seen,) if results or len(seen) <= 40 and row == seen else (row,):
                x, y = el["x"] + min(el["w"] // 2, 120), el["y"] + el["h"] // 2
                if name and len(name) <= 60 and not _NOT_A_CHAT.match(name) and not is_group(name) and _is_a_name(name) and 0 < x < frame.width and 0 < y < frame.height:
                    found.append((x, y, name))
        return found

    def _means(self, heard: str, name: str) -> bool:
        """From here on the request names them as they are written: what the safety gate shows, and whose title is checked."""
        if set(re.findall(r"[^\W_]+", heard.lower())) <= set(re.findall(r"[^\W_]+", name.lower())):
            return True  # "Jordan Reed" is Jordan Miles Reed
        task = self.task.replace(heard, name)
        if task == self.task or not (who := chat_with(task)) or not is_their_chat(search_name(task, who), name):
            return False
        self._log("name_heard", chars=len(heard))
        self.task = task
        return True

    def _asks_who(self, heard: str, names: list[str]) -> None:
        if self.ask_name is not None:
            self.ask_name(heard, names, self.task)

    async def _nearest_chat(self, full: str, who: str, frame: Frame, ran: int, clicks: int) -> str:
        """Their conversation among all that a word of the name, or the beginning of one, brings up: the one called that,
        else the one that sounds like it."""
        typed = self._chat_query.lower()

        async def look():
            return [c for c in await self._people() if any(w.lower().startswith(typed) for w in re.findall(r"[^\W_]+", c[2]))]

        shown = await self._shown_by_search(look)
        if shown:  # the rest of the list may be a moment behind
            await asyncio.sleep(min(0.2, self.SEARCH_S))
            shown = await look() or shown
        self._chat_people = tuple(dict.fromkeys([*self._chat_people, *(c[2] for c in shown)]))
        # "Text Nora Smith Dinner Is Ready": Nora Smith is in the list.
        begins = [n for n in self._chat_people if " " in n and f"{full} ".lower().startswith(f"{n} ".lower())]
        match = heard_names.best(full, self._chat_people, self.heard_names.recent if self.heard_names is not None else ())
        sure = max(begins, key=len) if begins else match.sure
        if sure and (begins or self._means(full, sure)):
            self._chat_tries = None
            if self.heard_names is not None:
                self.heard_names.found(sure)
            spots = [c for c in shown if c[2].lower() == sure.lower()]
            if not spots:  # an earlier search had listed them
                self._chat_tries = []
                return await self._type_search(max(heard_names.words_of(sure), key=len), frame)
            self._chat_pick = sure, ran, clicks
            return self._click(*spots[0][:2], self.ring.newest() or frame, sure)
        if self._chat_tries:
            return await self._type_search(self._chat_tries.pop(0), frame)
        near = list(match.near) or [n for n in self._chat_people if same_name(who, n)][:4]
        if near:
            self._asks_who(full, near)
            ask = f"Did you mean {near[0]}?" if len(near) == 1 else "Who do you mean?"
            return self._not_sent(f"I found no conversation with {full}, only {' | '.join(near)}. I sent nothing. {ask}")
        if groups := await self._groups_with(full):
            return self._not_sent(f"I found no conversation with only {full}, just {' | '.join(groups[:3])}. I sent nothing. Which one do you mean?")
        self._asks_who(full, [])
        return self._not_sent(f"I found no conversation with {full}, so I sent nothing.")

    async def _app_field(self, names: re.Pattern) -> tuple[int, int] | None:
        """A field of an app by its name or placeholder, also at the top of the
        screen: `_named` leaves that part out for a web page's bar."""
        frame = self.ring.newest()
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        found = [
            (el["y"], el["x"] + el["w"] // 2, el["y"] + el["h"] // 2) for el in controls
            if el.get("role") in FIELD_ROLES and _usable(el) and any(names.fullmatch(" ".join(str(el.get(k) or "").split())) for k in ("title", "label", "placeholder", "help"))
        ]  # fmt: skip
        return (min(found)[1], min(found)[2]) if found else None

    async def _top_chat(self, name: str) -> tuple[int, int, str] | None:
        """The conversation in the search results that is meant, when it is only one."""
        found = await self._chats_for(name)
        return found[0] if len(found) == 1 else None

    async def _chats_for(self, name: str) -> list[tuple[int, int, str]]:
        """The conversations in the search results that `name` can mean, each once. For one person, never a group: 22
        December, "Mom, Dad, and Nora" stood above Nora's own. For a group, the one with nobody else in it."""
        found: dict[str, tuple[int, int, str]] = {}
        for c in await self._chats_with(name):
            if is_their_chat(name, c[2]) if is_group(name) else not is_group(c[2]) and _is_a_name(c[2]):
                found.setdefault(c[2].lower(), c)
        rows = list(found.values())
        want = re.findall(r"[^\W_]+", name.lower())
        if not rows:  # "Nora from the gym", or one that is no name at all: the title says whose it is once it is open
            return [c for c in await self._chats_with(name) if not is_group(c[2])][:1] if not is_group(name) else []
        have = [re.findall(r"[^\W_]+", c[2].lower()) for c in rows]
        # Called exactly that; else with that word in the name as it was said; else by that first name.
        for fits in (lambda h: h == want, lambda h: set(want) <= set(h) and h[0] == want[0], lambda h: set(want) <= set(h)):
            if best := [c for c, h in zip(rows, have) if fits(h)]:
                return best
        return rows

    async def _lists_chats(self) -> bool:
        """The app tells what is in its window: then nobody in the results is nobody at all."""
        frame = self.ring.newest()
        return bool(self.controls is not None and frame is not None and await self.controls(frame))

    async def _longer_names(self, name: str) -> list[str]:
        """People whose name only begins like that: "Dana" for "Dan"."""
        found = await self._chats_with(name, whole=False)
        return list(dict.fromkeys(c[2] for c in found if not is_group(c[2]) and _is_a_name(c[2])))

    async def _groups_with(self, name: str) -> list[str]:
        """The groups that this person is in, when the results have no conversation with them alone."""
        return [] if is_group(name) else list(dict.fromkeys(c[2] for c in await self._chats_with(name) if is_group(c[2])))

    async def _chats_with(self, name: str, whole: bool = True) -> list[tuple[int, int, str]]:
        frame = self.ring.newest()
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        # The results lie over the list of conversations: what is under them cannot be clicked.
        controls = [el for el in controls if el.get("layer") == "popover"] or controls
        words = [w for w in re.findall(r"[^\W_]+", name.lower()) if w != "and"]
        found = []
        for el in controls:
            seen = name_of(el)
            have = re.findall(r"[^\W_]+", seen.lower())
            if (
                el.get("role") in FIELD_ROLES or not words or _NOT_A_CHAT.match(seen) or len(seen) > 80
                or not all(any(same_name(w, h) or not whole and h.startswith(w) for h in have) for w in words)
            ):  # fmt: skip
                continue
            x, y = el["x"] + min(el["w"] // 2, 120), el["y"] + el["h"] // 2
            if 0 < x < frame.width and 0 < y < frame.height:
                found.append((x, y, " ".join(seen.split())))
        return sorted(found, key=lambda c: c[1])

    async def _arrived(self, frame: Frame) -> str:
        """ "Go to the exams for MA 11010" is done when "Study by Exam" on that
        card has opened. 20 December, a test: the model went on and started
        the first exam."""
        card, self._card = self._card, None
        if card is None or not self._leads() or not goes_there(self.task, card[0]):
            return ""
        now = await self._new_frame(card[1], 5.0)
        if self._same_page(card[1], now) or self._stopping():
            return ""
        return f"done {quote(f'Opened: {card[0]}')}"

    async def _read_page(self) -> str:
        """The address of the page in front, "" when it is unknown."""
        if self.page_address is None or self.cfg.dry_run or not is_browser(self.frontmost_app()):
            return ""
        return await self.page_address() or ""

    async def _see_page(self) -> None:
        self._page_before, self._page = self._page, await self._read_page()

    async def _their_videos(self) -> str:
        """The address of the videos of the channel that is open, or of the one
        whose video is open; "" when the address in the browser shows neither."""
        if pages.channel_of(self._page):
            return pages.channel_home(self._page) + "/videos"
        if not pages.on_a_video(self._page) or (frame := self.ring.newest()) is None:
            return ""
        link = pages.owner_link(await self._controls_now(frame) or [], frame.width, frame.height)
        return pages.channel_home(link["url"]) + "/videos" if link else ""

    async def _their_channel(self, frame: Frame, turn: int) -> str:
        """ "Go to this YouTuber's channel" from a video of theirs: the link
        beside Subscribe, and done once the address is the channel's. 21
        December: 49 s, and the owner was subscribed on the way."""
        way = self._to_channel
        if way is None:
            if turn != 1 or not self._leads():
                return ""
            if not pages.asks_for_their_channel(self.task):
                return await self._named_channel(frame)
            way = self._to_channel = pages.ToChannel()
            if pages.channel_of(self._page) and not pages.is_channel_home(self._page):
                way.url, way.stage = pages.channel_home(self._page), "opened"  # its Videos tab: to the first one
                self._fresh_step()
                return f"open {quote(way.url)}"
        if self._stopping():
            return ""
        await self._does("Looking for the channel" if way.stage in ("look", "results") else "" if way.stage == "over" else "Opening the channel")
        if way.stage == "results":
            return await self._channel_found(way)
        failed = bool(self.timings and self.timings[-1].extra.get("error"))  # the click was not sent
        if way.stage in ("clicked", "opened") and not failed:
            for _ in range(20):  # 5 s at most for the page to open
                if pages.is_channel_home(self._page) or self._stopping():
                    break
                await asyncio.sleep(0.25)
                self._page = await self._read_page()
        if pages.channel_of(self._page) and (way.stage != "opened" or pages.is_channel_home(self._page)):
            # Also when the model found the way.
            way.stage = "over"
            self._log("their_channel", ok=True)
            return f"done {quote(f'On the channel of {way.name}' if way.name else 'On the channel')}"
        if way.stage == "clicked":
            way.stage = "opened"
            self._fresh_step()
            return f"open {quote(way.url)}"
        if way.stage != "look" or not pages.on_a_video(self._page):
            way.stage = "over"
            return ""  # the model looks
        link = pages.owner_link(await self._controls_now(frame) or [], frame.width, frame.height)
        for _ in range(6 if way.scrolls else 0):
            # 23 December: a long page was still on its way to the top when it was looked at, and was scrolled past the row.
            if link is not None or self._stopping():
                break
            await asyncio.sleep(0.2)
            self._reading = None  # asked anew
            link = pages.owner_link(await self._controls_now(frame) or [], frame.width, frame.height)
        if link:
            way.stage, way.name, way.url = "clicked", name_of(link), pages.channel_home(link["url"])
            return self._click(link["x"] + link["w"] // 2, link["y"] + link["h"] // 2, frame, way.name or "the channel")
        way.scrolls += 1
        if way.scrolls > 2:
            way.stage = "over"
            return ""
        return self._scroll(-9000 if way.scrolls == 1 else self._stride(HUNT_SCROLL))  # to the top; in theater mode it is lower

    async def _named_channel(self, frame: Frame) -> str:
        """ "Go to Nora Films' channel": from her video by the link beside Subscribe, else by YouTube's own search for channels.
        Nothing is played there."""
        name = pages.named_channel(self.task)
        if not name or self.cfg.dry_run or self.cfg.guide:
            return ""
        await self._does("Looking for the channel")
        way = self._to_channel = pages.ToChannel(stage="results", search=name)
        self._log("named_channel")
        if here := pages.channel_of(self._page):
            if like_the_name(here.rpartition("/")[2].lstrip("@"), name):
                way.stage, way.name, way.url = "opened", name, pages.channel_home(self._page)
                self._fresh_step()
                return f"open {quote(way.url)}"
        elif pages.on_a_video(self._page) and (link := pages.owner_link(await self._controls_now(frame) or [], frame.width, frame.height)):
            if like_the_name(name_of(link), name) or like_the_name(pages.channel_of(link["url"]).rpartition("/")[2].lstrip("@"), name):
                way.stage, way.name, way.url = "clicked", name_of(link), pages.channel_home(link["url"])
                return self._click(link["x"] + link["w"] // 2, link["y"] + link["h"] // 2, frame, way.name)
        self._fresh_step()
        return f"open {quote(channel_search(name))}"

    async def _channel_found(self, way: pages.ToChannel) -> str:
        """YouTube's page of channels is loading, or there: on to the one that was named."""

        async def there():
            self._reading, self._page = None, await self._read_page() or self._page
            if not is_results(self._page):
                return None
            newest = self.ring.newest()
            return pages.channel_in_results(await self._controls_now(newest) or [], way.search) if newest is not None else None

        link = await self._until(there, 7.0)
        if self._stopping():
            return ""
        if link is not None:
            way.name, way.url = way.search, pages.channel_home(link["url"])
        elif handle := await first_handle(self.provider, self.ring.newest(), way.search):
            way.name, way.url = way.search, f"https://www.youtube.com/@{handle}"
        else:
            way.stage = "over"
            self.feedback.append(f"Click the channel {way.search} on this page. Do not play a video.")
            return ""
        way.stage = "opened"
        self._fresh_step()
        return f"open {quote(way.url)}"

    async def _show_video(self, frame: Frame) -> str:
        """The video with a known title, from YouTube's results: clicked, and
        looked at. 19 December: another one was opened and called the right one."""
        v = self._video
        if v is None or v.stage == "over" or self._stopping():
            return ""
        await self._does("Looking for the video" if v.stage == "results" else "Opening the video")
        frame = await self._new_frame(v.before, 5.0) if v.before is not None else frame
        if v.stage == "results":
            seen = await find_on_page(
                self.provider, frame, f'find the video "{v.title}"' + (f" by {v.maker}" if v.maker else "")
            )
            if seen and not right_video(seen, v.title, v.maker):
                seen = ""
            self._log("video_result", found=bool(seen))
            if not seen:
                v.screens += 1
                if v.screens > 2:
                    v.stage = "over"
                    shown = v.said.rstrip(" .") + ". I did not find it on YouTube; these are the results."
                    return f'answer {quote(shown)}\ndone "answered"'
                v.before = None
                return self._scroll(self._stride(READ_SCROLL))
            el = closest_link(await self._controls_now(frame) or [], seen)
            spot = (
                (el["x"] + min(el["w"] // 2, 150), el["y"] + min(el["h"] // 2, 30))
                if el
                else await find(self.eyes, f'the title of the video "{seen}"', frame)
            )
            if spot is None:
                v.stage = "over"
                return ""
            v.stage, v.before = "opened", frame
            return self._click(*spot, frame, seen)
        playing = await open_title(self.provider, frame)
        if playing and not right_video(playing, v.title, v.maker):
            if v.tries:
                v.stage = "over"
                shown = v.said.rstrip(" .") + ". I did not find it on YouTube; another video is open now."
                return f'answer {quote(shown)}\ndone "answered"'
            v.tries, v.stage, v.before = 1, "results", frame
            self._fresh_step()
            return "press cmd+["
        v.stage = "over"
        return f"answer {quote(v.said)}\ndone {quote(f'Opened: {playing or v.title}')}"

    # ----------------------------------------------------- the user's own comment
    async def _delete_comment(self, frame: Frame, turn: int) -> str:
        """Deletes a comment through its own menu. 19 December: asked three
        times, the 4B typed the comment again and said it was deleted."""
        c = self._comment
        if c is None:
            if turn != 1 or not self._leads() or not deletes_comment(self.task) or not is_browser(self.frontmost_app()):
                return ""
            m = _COMMENT_SAYS.search(self.task)
            c = self._comment = Comment(m["text"].strip(" \"'“”") if m else self.last_posted)
        if c.stage == "over":
            return ""
        await self._does("Looking for the comment" if c.stage == "look" else "Deleting the comment")
        frame = self.ring.newest() or frame
        if c.stage == "look":
            which = (
                f'the comment that says "{c.text[:200]}" (heard by ear, so a few words may differ)'
                if c.text
                else "a comment that they wrote themselves"
            )
            seen = _or_nothing(await _ask(self.provider, COMMENT_PROMPT.format(which=which), frame, 80), 300)
            if seen and c.text and not same_title(seen, c.text):
                seen = ""
            self._log("comment", found=bool(seen), screen=c.screens)
            if not seen:
                if not c.text:
                    c.stage = "over"
                    return f"say {quote('I cannot tell which comment is yours. What does it say?')}"
                if c.screens >= COMMENT_SCREENS:
                    c.stage = "over"
                    return f"say {quote('I did not find that comment on this page, so nothing was deleted.')}"
                c.screens += 1
                return self._scroll(self._stride(700))
            c.text = seen
            spot = await find(self.eyes, f'the comment text "{seen[:100]}"', frame)
            if spot is None:
                c.stage = "over"
                return ""
            c.spot, c.stage = spot, "menu"
            self._fresh_step()
            return f"move {round(spot[0] * 1000 / frame.width)} {round(spot[1] * 1000 / frame.height)}"  # its menu shows under the pointer
        if c.stage == "menu":
            row = [
                el for el in await self._controls_now(frame) or []
                if el.get("role") not in TEXT_ROLES and _usable(el) and _MENU.match(name_of(el)) and abs(el["y"] + el["h"] // 2 - c.spot[1]) <= 70 and el["x"] > c.spot[0]
            ]  # fmt: skip
            if row:
                el = min(row, key=lambda el: abs(el["y"] + el["h"] // 2 - c.spot[1]))
                spot = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            else:
                spot = await find(
                    self.eyes, f'the three dots menu button at the right of the comment "{c.text[:60]}"', frame
                )
            if spot is None or abs(spot[1] - c.spot[1]) > 90:
                return self._not_deleted("I found the comment, but no menu to delete it with. Nothing was deleted.")
            c.stage = "delete"
            return self._click(*spot, frame, "the three dots of the comment")
        if c.stage == "delete":
            hit = await self._button(
                frame,
                re.compile(r"\W*(?:delete|remove)(?: (?:comment|post|reply|it))?\W*", re.I),
                "deletes the comment, in a small menu that is open",
            )
            if hit is None or not _DELETE.match(hit[2]):
                if c.tries == 0:  # the menu did not open
                    c.tries, c.stage = 1, "menu"
                    self._fresh_step()
                    return f"move {round(c.spot[0] * 1000 / frame.width)} {round(c.spot[1] * 1000 / frame.height)}"
                return self._not_deleted(
                    "The comment's menu has no Delete in it. Is it written with another account? Nothing was deleted."
                )
            c.stage = "sure"
            return self._click(*hit[:2], frame, hit[2])
        if c.stage == "sure":
            c.stage = "gone"
            hit = await self._button(
                frame,
                re.compile(r"\W*(?:yes,? )?(?:delete|remove|confirm|yes|ok)(?: (?:comment|post|reply|it))?\W*", re.I),
                "confirms deleting, in a window that asks whether to delete the comment",
            )
            if hit is not None:
                return self._click(*hit[:2], frame, hit[2])
        which = f'the comment that says "{c.text[:200]}"'
        still = _or_nothing(
            await _ask(self.provider, COMMENT_PROMPT.format(which=which), self.ring.newest() or frame, 80), 300
        )
        c.stage = "over"
        if still and same_title(still, c.text):
            return f"say {quote('I pressed Delete, but the comment is still there.')}"
        return f"done {quote('Deleted the comment: ' + c.text[:80])}"

    async def _comment_box(self) -> tuple[dict | None, str]:
        """Where a comment is typed, when it is on the screen, and what stands in it. Before the click it is a line that says
        "Add a comment..."; then a box by that name."""
        self._reading, frame = None, self.ring.newest()
        controls = [el for el in await self._controls_now(frame) or [] if _usable(el)]
        found = []
        for el in controls:
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            names = [" ".join(str(el.get(k) or "").split()) for k in ("title", "label", "placeholder", "help", "value")]
            if not any(comments.BOX.fullmatch(n) for n in names) or not (0 < x < frame.width and 0.13 * frame.height < y < 0.96 * frame.height):
                continue
            field = el.get("role") in FIELD_ROLES
            said = names[-1] if field and not comments.BOX.fullmatch(names[-1]) else ""
            found.append((not field, y, el, said))
        if not found:
            return None, ""
        *_, el, said = min(found, key=lambda f: f[:2])
        return el, said

    async def _write_comment(self, frame: Frame, turn: int) -> str:
        """Writes a comment under the open video (comments.py). Nothing is typed until the box has the keys."""
        c = self._new_comment
        if c is None:
            if turn != 1 or not self._leads() or (c := comments.new_comment(self.task)) is None or not is_browser(self.frontmost_app()):
                return ""
            if not pages.on_a_video(self._page) and (self._page or not await self._video_open()):
                return ""
            self._new_comment = c
        if c.stage == "over" or self._stopping():
            return ""
        await self._does({"look": "Looking for the comment box", "sent": "Posting the comment"}.get(c.stage, "Writing the comment"))
        if c.stage == "start":
            if not c.text:
                c.text = await comments.written(self.provider, c.what, await open_title(self.provider, frame))
                if not c.text:
                    c.stage = "over"
                    return ""
            c.stage = "look"
            self._log("comment_new", posts=c.posts, words=len(c.text.split()))
            if (await self._comment_box())[0] is None and not await self._player_shows():
                return self._scroll(-9000)  # it is right under the video, and may be above what shows now
        if c.stage == "look":
            box, _ = await self._until_box(1.2 if c.screens else 0.0)
            if box is None:
                read = await self.page_text() if self.page_text is not None and c.screens > 1 else None
                if read and any(comments.OFF.search(t) for t in read[0]):
                    return self._no_comment("Comments are turned off for this video. Nothing was typed.")
                if not c.screens:
                    c.far = await self._unfolded()
                if c.screens >= (comments.SCREENS_OPEN if c.far else comments.SCREENS):
                    return self._no_comment("I did not find the box for a comment on this page. Nothing was typed.")
                c.screens += 1
                self._fresh_step()
                return self._scroll(self._stride(HUNT_SCROLL))
            c.stage, c.clicks = "clicked", c.clicks + 1
            self._fresh_step()
            return self._click(box["x"] + box["w"] // 2, box["y"] + box["h"] // 2, self.ring.newest() or frame, "Add a comment")
        if c.stage == "clicked":
            if not await self._has_keys():
                if self._stopping():
                    return ""
                if c.clicks < 3:
                    c.stage = "look"
                    return await self._write_comment(frame, turn)
                return self._no_comment("I could not get the cursor into the box for a comment, so I typed nothing. Are you signed in to YouTube?")
            _, before = await self._comment_box()
            c.stage = "typed"
            if before and comments.there([before], c.text):
                return await self._write_comment(frame, turn)  # it stands there from the time before
            if before and not (self.last_posted and comments.there([before], self.last_posted)):
                return self._no_comment(f"There is something in the box already: {before[:80]}. I left it as it is.")
            self._fresh_step()
            return "\n".join([*(["press cmd+a"] if before else []), *type_lines(c.text)])

        async def shows():
            _, now = await self._comment_box()
            if comments.there([now], c.text):
                return True
            read = await self.page_text() if self.page_text is not None else None
            return bool(read) and comments.there(read[0], c.text)

        if c.stage == "sent":
            c.stage = "over"

            async def gone():
                box, now = await self._comment_box()
                return box is not None and not now

            posted = await self._until(gone, 4.0)
            return f"done {quote(('Posted: ' if posted else 'I pressed Comment, have a look whether it is posted: ') + c.text[:120])}"
        if not await self._until(shows, 3.0):
            return "" if self._stopping() else self._no_comment("I typed the comment, but I do not see it in the box. Have a look before you post it.")
        if not c.posts:
            c.stage = "over"
            return f"done {quote('It is in the box, and not posted: ' + c.text[:120])}"
        box, _ = await self._comment_box()
        row = [
            el for el in await self._controls_now(self.ring.newest() or frame) or []
            if el.get("role") == "AXButton" and _usable(el) and comments.SEND.fullmatch(name_of(el)) and (box is None or 0 <= el["y"] - box["y"] < 260)
        ]  # fmt: skip
        if not row:
            return self._no_comment("The comment is in the box, but I do not see the button to post it.")
        await self._does("Posting the comment")
        c.stage, el = "sent", min(row, key=lambda el: el["y"])
        self._fresh_step()
        return self._click(el["x"] + el["w"] // 2, el["y"] + el["h"] // 2, self.ring.newest() or frame, "Comment")

    async def _until_box(self, seconds: float) -> tuple[dict | None, str]:
        """The comments load once the page is scrolled to them."""

        async def look():
            box, said = await self._comment_box()
            return (box, said) if box is not None else None

        return await self._until(look, seconds) or (None, "")

    def _no_comment(self, why: str) -> str:
        self._new_comment.stage = "over"
        return f"say {quote(why)}"

    def _not_deleted(self, why: str) -> str:
        self._comment.stage = "over"
        return f"say {quote(why)}"

    # ------------------------------------------------ what the open video says
    async def _until(self, look, seconds: float):
        """What `look` finds, asked again until it finds something or time is up."""
        until = time.monotonic() + seconds
        while not self._stopping():
            if (found := await look()) or time.monotonic() >= until:
                return found
            await asyncio.sleep(0.4)
        return None

    async def _at_rest(self, name: re.Pattern) -> tuple[int, int, str] | None:
        """That field, once it has stood still for two looks; None when it does not. 26 December, Zen: the panel was still sliding open, its link "Ask
        Gemini" came under the click, and the question went to Gemini's own website."""
        until, last, same = time.monotonic() + 3.0, None, 0
        while time.monotonic() < until and not self._stopping():
            self._reading = None
            now = await self._named(name, FIELD_ROLES)
            same = same + 1 if now and last and max(abs(now[0] - last[0]), abs(now[1] - last[1])) <= 1 else 0
            last = now
            if same >= 2:
                return last
            await asyncio.sleep(0.3)  # after the look, not before the first: still for as long, and 0.3 s sooner
        return None

    async def _ready_in_panel(self) -> tuple[int, int, str] | None:
        """The panel's "Summarize the video". 26 December, Zen: under an earlier question it was scrolled out of the panel, was
        still listed above it, and the click went to the player: nothing was asked, and the transcript was read."""
        self._reading = None
        frame = self.ring.newest()
        tops = [el["y"] for el in await self._controls_now(frame) or [] if _PANEL_TOP.fullmatch(str(el.get("value") or ""))] if frame else []
        hit = await self._named(_READY_SUM, links=False)
        return hit if hit and tops and hit[1] > min(tops) else None

    async def _has_keys(self) -> bool:
        """The cursor is in a text field, and still there more than a second after the click: YouTube draws the Ask panel anew
        about then, and the cursor is gone (26 December, Safari: a question went to the page and "t" made it a theater)."""

        async def look():
            # Not the search or a comment, where the cursor may have been before the click.
            return self._in_text_field() and not _OTHER_FIELD.search(getattr(self, "focused_name", str)() or "")

        return bool(await self._until(look, 2.6))

    async def _star(self) -> tuple[int, int, str] | None:
        """YouTube's Ask button. Not the link "Ask Gemini" in its open panel,
        which leaves the page: that is what was found at 23:10 on 21 December."""
        return await self._named(_ASK, links=False)

    async def _on_page(self, names: re.Pattern, roles: set[str] | None = None) -> dict | None:
        """Ask's button (`names`), or its field (with `roles`), wherever it is on the page: whole, also above and below the
        window. None when the page does not say it, or the app cannot read a whole page."""
        frame = self.ring.newest()
        if self.whole_page is None or frame is None:
            return None
        try:
            controls = await self.whole_page(frame) or []
        except Exception:  # the rest goes by what the screen shows
            return None
        found = []
        for el in controls:
            said = [name_of(el), " ".join(str(el.get("placeholder") or "").split())] if roles else [name_of(el)]
            if _usable(el) and (el.get("role") in roles if roles else el.get("role") == "AXButton") and any(names.fullmatch(n) for n in said):
                found.append(el)
        if not roles and len(found) > 1:  # the one beside Like and Share, not a button of that name further down
            row = [el["y"] for el in controls if el.get("role") == "AXButton" and _VIDEO_ROW.fullmatch(name_of({**el, "value": ""}))]
            found.sort(key=lambda el: (min((abs(el["y"] - y) for y in row), default=0), el["y"]))
            return found[0]
        return min(found, key=lambda el: el["y"], default=None)

    def _off_by(self, el: dict) -> int:
        """How far to scroll until `el` is well inside the window, 0 when it is. 28 December, 13:43: a scroll of 612 had left
        only the upper rim of Ask's field above the bottom of the screen. It was clicked three times there, the cursor never
        came, and the transcript was read instead."""
        frame = self.ring.newest()
        top, bottom = self._seen(frame)
        tall = bottom - top
        first, last = top + max(0.2 * tall, 0.15 * frame.height), bottom - 0.08 * tall
        if first <= el["y"] and el["y"] + el["h"] <= last:
            return 0
        return round(el["y"] + el["h"] / 2 - top - 0.62 * tall)

    def _bring(self, v: va.VideoAsk, el: dict) -> str:
        """The scroll that puts it there, "" when it stands well, or when the page does not go any further."""
        dy = self._off_by(el)
        if not dy or v.brings >= PANEL_BRINGS or v.brings and abs(el["y"] - v.stood) < 4:
            return ""
        v.brings, v.stood = v.brings + 1, el["y"]
        v.down = max(0, v.down + dy)
        self._log("ask_brought", y=el["y"], h=el["h"], dy=dy, times=v.brings)
        return self._scroll(dy)

    async def _ask_comes(self) -> str:
        """Waits for the Ask button of a page that may still be loading: "here" on the screen, "page" elsewhere on it, "" when
        the other buttons of the video are there and it has none."""
        since = None

        async def look():
            nonlocal since
            self._reading = None
            if await self._star():
                return "here"
            if await self._on_page(_ASK):
                return "page"
            read = await self.page_text() if self.page_text is not None else None
            names = [" ".join(b.split()) for b in read[1]] if read else []
            if any(_ASK.fullmatch(n) for n in names):
                return "page"
            if any(_VIDEO_ROW.fullmatch(n) for n in names) or read is None:
                since = since or time.monotonic()
                if time.monotonic() - since >= NO_ASK_S:
                    return "none"
            return None

        found = await self._until(look, ASK_COMES_S)
        return found if found in ("here", "page") else ""

    def _not_asked(self, v: va.VideoAsk, why: str) -> str:
        """The user named the panel, and it cannot be had: that is said, and nothing else is tried."""
        v.stage = "over"
        self._log("ask_panel_not_reached", why=why)
        return "\n".join([*self._back_to_video(v), f"say {quote(why)}"])

    async def _named(
        self, names: re.Pattern, roles: set[str] | None = None, links: bool = True
    ) -> tuple[int, int, str] | None:
        """The topmost control with this name on the screen as it is now. With
        `roles`, a text field: a click in any free part of it will do."""
        frame = self.ring.newest()
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        usable = [el for el in controls if el.get("role") not in TEXT_ROLES and _usable(el)]
        found = []
        for el in usable:
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            name = (
                " ".join(str(el.get("placeholder") or "").split())
                if roles and not names.fullmatch(name_of(el))
                else name_of(el)
            )
            role = el.get("role")
            # 25 December: the panel's ready question "Summarize the video" lay under the field, over all of it.
            others = [o for o in controls if o.get("role") != "AXButton" or o.get("layer")] if roles and names is _ASK_FIELD else controls
            if (
                not names.fullmatch(name)
                or (roles is not None and role not in roles)
                or (role == "AXLink" and not links)
            ):
                continue
            # 21 December, 23:10: a suggested question had scrolled half under the Ask panel's field. Its
            # middle passed for covered, and the page was scrolled away from the open panel.
            spots = [y, el["y"] + el["h"] * 5 // 6, el["y"] + el["h"] // 6] if roles else [y]
            for spot, over in [*((spot, controls) for spot in spots), (y, others)]:
                if 0 < x < frame.width and 0 < spot < frame.height and not covered(el, x, spot, over, frame.height):
                    found.append((spot, x, name))
                    break
        if not found:
            return None
        y, x, name = min(found)
        return x, y, name

    async def _video_open(self) -> bool:
        """A YouTube video page, also scrolled down: the controls on the screen,
        else the buttons in the whole window, which the page text also has."""
        if await self._named(_VIDEO_PAGE):
            return True
        read = await self.page_text() if self.page_text is not None else None
        return bool(read) and any(_VIDEO_PAGE.fullmatch(" ".join(b.split())) for b in read[1])

    async def _more_of_it(self) -> tuple[int, int, str] | None:
        """The "more" that unfolds the video's description: right under the row with Like and Subscribe. 25 December: the one
        that was pressed stood at the left edge, away from it; the description stayed shut, and the page was gone through for
        a transcript six times. None while that row is not on the screen.

        26 December: on a channel with a subscription the row began at Like, "more" was 9 pixels too far left of that, and it
        was never pressed. So how far left counts only for a "Show more", and one in a column of others is the side menu's."""
        frame = self.ring.newest()
        controls = [el for el in (await self._controls_now(frame) if frame is not None else []) if _usable(el)]
        row = [el for el in controls if _VIDEO_ROW.fullmatch(name_of({**el, "value": ""}))]
        found = []
        for el in controls:
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            name = name_of({**el, "value": ""})
            if (
                el.get("role") in TEXT_ROLES or not _MORE.fullmatch(name) or not (0 < x < frame.width and 0 < y < frame.height)
                or not any(0 < y - r["y"] - r["h"] < 0.4 * frame.height for r in row) or covered(el, x, y, controls, frame.height)
            ):  # fmt: skip
                continue
            just = _JUST_MORE.fullmatch(name) is not None
            in_menu = len({o["y"] for o in controls if abs(o["x"] - el["x"]) <= 2 and abs(o["w"] - el["w"]) <= 2 and abs(o["y"] - el["y"]) > 4}) >= 2
            if just or not in_menu and x > min(r["x"] for r in row) - 0.25 * frame.width:
                found.append((not just, y, x, name))
        if not found:
            return None
        _, y, x, name = min(found)
        return x, y, name

    async def _unfolded(self) -> bool:
        """The page says that the description is open: it has a "Show less" now, or its button for the transcript."""
        read = await self.page_text() if self.page_text is not None else None
        names = [" ".join(b.split()) for b in read[1]] if read else []
        if self._asks is not None and any(_TRANSCRIPT.fullmatch(n) for n in names):
            self._asks.listed = True
        return any(_TRANSCRIPT.fullmatch(n) or _LESS.fullmatch(n) for n in names)

    async def _transcript_there(self) -> list[tuple[int, str]]:
        read = await self.page_text() if self.page_text is not None else None
        if read and self._asks is not None:
            self._asks.about = max(self._asks.about, va.description(read[0]), key=len)  # longer once it is unfolded
        return va.transcript(*read) if read else []

    # ----------------------------------------------- around the panel: the keyboard, other commands, a lookup
    look_up_thing = None  # the session's: a Hidden Lookup whose answer goes into the bubble
    video_answers: tuple = ()  # the session's: what was said about this video before, oldest first
    panel_heard = ""  # the whole of what the panel said: the bubble may have one sentence of it
    _asks: va.VideoAsk | None = None

    async def _about_video(self, frame: Frame, turn: int) -> str:
        """`_of_the_video`, with what comes before it and after it."""
        v = self._asks
        if v is None and turn == 1 and self._leads():
            v = self.video_question
        if v is not None and v.stage == "start" and is_browser(self.frontmost_app()):
            if v.first:
                self._asks = v
                commands, v.first = v.first, []
                if lines := [*await self._leave_box(v, always=True), *await self._commands(v, commands, frame)]:
                    return "\n".join(lines)
            if v.kind == "chain":
                self._asks, v.stage = v, "over"
                if v.by is None:
                    return await self._finish(v, 'done "Done"', frame)
                await self._does("Skipping in the video")
                return await self._finish(v, await self._skip_keys(v.by, frame, self._in_text_field()), frame)
            if v.naming and (name := self._name_before(v.naming)):
                self._asks = v
                return await self._finish(v, await self._look_the_thing_up(v, v.naming, name), frame)
        return await self._finish(self._asks or v, await self._of_the_video(frame, turn), frame)

    async def _finish(self, v: va.VideoAsk | None, written: str, frame: Frame) -> str:
        """The lines that end the task: before them the keyboard goes back from the panel, and the commands that were to
        follow the skip are done. Only after a skip that was done."""
        lines = written.split("\n") if written else []
        at = next((i for i, line in enumerate(lines) if line.startswith(("done ", "say ", "answer ", "open "))), None)
        if v is None or at is None:
            return written
        follows = bool(v.then) and lines[at].startswith(("done ", 'say "I pressed', 'say "I clicked'))
        more = await self._leave_box(v, always=follows)
        if follows:
            commands, v.then = v.then, []
            more += await self._commands(v, commands, frame)
        return "\n".join([*lines[:at], *more, *lines[at:]])

    async def _leave_box(self, v: va.VideoAsk, always: bool = False) -> list[str]:
        """Takes the keyboard out of the Ask panel. 28 December, the owner: "I was watching a video, asked something in the ask
        box, but pressed the right arrow. instead of fast forwarding, it jumped my view to the ask box because my typing cursor
        was still there". A click on a bare place of YouTube's top bar, which neither pauses the video nor presses anything.
        Not out of another field, and not when something has been typed there since. `always`: keys are to follow."""
        if self._in_text_field():
            if not always:
                if not v.asked or _OTHER_FIELD.search((getattr(self, "focused_name", str)() or "").replace("Load in progress", "")):
                    return []
                if await self._left_in_field():
                    return []
        elif not (v.asked and v.at):  # the link that was clicked in the panel has the keyboard
            return []
        frame = self.ring.newest()
        spot = empty_spot(await self._controls_now(frame) if frame is not None else [], self._windows())
        if spot is None:
            return []
        return [self._click(*spot, frame, "empty space"), self._over_the_video()]

    async def _commands(self, v: va.VideoAsk, commands: list, frame: Frame) -> list[str]:
        """The lines for "unmute", "full screen" and the like. The volume of the Mac is set here and needs none."""
        lines = []
        for c in commands:
            self._reading = None
            controls = await self._controls_now(self.ring.newest() or frame) or []
            want, kind = c.want, c.kind
            if kind == "louder":
                quiet = player_muted(controls)
                if want == "unmute" or quiet or quiet is None and c.back and v.muted:
                    want, kind = "unmute", "video"
                else:
                    kind = "volume"
            if kind == "volume":
                if not self.cfg.dry_run:
                    try:
                        await asyncio.to_thread(volume.change, want)
                    except volume.VolumeError as exc:
                        self._log("chain_volume", error=str(exc))
                continue
            wins = self._windows()
            keys = video_lines(want, controls, True, False, wins[0] if wins else None)
            self._log("chain_command", want=want, lines=len(keys or []))
            lines += keys or []
        if lines and self._in_text_field() and empty_spot(controls, self._windows()) is None:
            lines = ["press tab", *lines]
        return lines

    def _name_before(self, fact: thing_asks.Fact) -> str:
        return next((name for said in reversed(self.video_answers) if (name := thing_asks.name_in(said, fact.noun))), "")

    async def _look_the_thing_up(self, v: va.VideoAsk, fact: thing_asks.Fact, name: str) -> str:
        """The thing's name has the place of "the crane in the video" in a Hidden Lookup (thing_asks.py). The page goes back
        and the keyboard leaves the panel first: the lookup takes a while, and the user is watching again."""
        v.stage, v.found = "lookup", (fact, name)
        if lines := [*(await self._up_to_player(v) if v.asked else []), *await self._leave_box(v)]:
            return "\n".join(lines)
        return await self._looked_thing(v)

    async def _looked_thing(self, v: va.VideoAsk) -> str:
        (fact, name), v.stage = v.found, "over"
        self._log("ask_look_up", what=fact.what)
        words = None
        if self.look_up_thing is not None:
            words = await self.look_up_thing(thing_asks.look_up_question(fact, name), thing_asks.not_found(fact, name), name)
        if words is None:  # not allowed, offline, or kept local
            said = v.panel_said or f"It is the {name}. I did not look up {thing_asks.look_up_question(fact, name).lower()}."
            return f'answer {quote(said)}\ndone "answered"'
        return 'done "answered"'

    async def _name_from_panel(self, v: va.VideoAsk, fact: thing_asks.Fact, said: str, frame: Frame) -> str:
        """The panel's answer does not have the fact: the name is taken from it, or from an answer before, or else the panel
        is asked for it."""
        if name := max(thing_asks.name_in(said, fact.noun), self._name_before(fact), key=len):  # the fuller one
            v.panel_said = said
            return await self._look_the_thing_up(v, fact, name)
        v.naming, v.panel_said, v.stage = fact, said, "panel"
        v.question, v.shuts, v.tries = thing_asks.name_question(fact), False, 0
        return await self._of_the_video(frame, 2)

    async def _of_the_video(self, frame: Frame, turn: int) -> str:
        """A summary of the open video, or an answer about it: from Gemini behind
        YouTube's Ask button, else from the transcript and the model on this Mac."""
        v = self._asks
        if v is None:
            if turn != 1 or not self._leads():
                return ""
            v = va.VideoAsk("views", "", loose=True, sends=va.sends_to(self.task)[0]) if asks_views(self.task) else self.video_question or va.video_ask(self.task)
            if v is None:
                return ""
            self._asks = v
        if v.stage == "over" or self._stopping():
            if v.reading is not None:
                v.reading.cancel()
            return ""
        if v.stage == "lookup":
            return await self._looked_thing(v)
        if not is_browser(self.frontmost_app()):
            return self._not_asked(v, NO_VIDEO_TO_ASK) if v.named and v.stage == "start" else ""
        if v.stage == "start":
            if v.after and not any(c.verb in ("click", "open") for c in self._ran):
                return ""
            if not v.shown and not await self._video_open() and (
                v.after or v.loose or v.named and self._page or await youtube_video(self.provider, frame, "") == "no"
            ):
                if v.named:
                    return self._not_asked(v, NO_VIDEO_TO_ASK)
                if not v.after:
                    v.stage = "over"  # something else is meant
                return ""
            if not v.question and v.kind == "question":
                return self._not_asked(v, "What shall I ask in the Ask panel? Say it with the question.")
            v.stage = "ask"
            self._log("about_video", kind=v.kind, note=v.note)
        await self._does({"ask": "Asking about the video", "panel": "Asking about the video", "type": "Asking about the video", "read": "Waiting for the answer", "linked": "Skipping to that part of the video", "landed": "Skipping to that part of the video"}.get("" if v.kind == "views" else v.stage, ""))
        if v.kind == "views":  # neither Gemini nor the transcript has them, the page has
            v.stage = "over"
            read = await self.page_text() if self.page_text is not None else None
            if not read or not (shown := of_the_open_one(read[0])):
                return ""
            return f'answer {quote(f"This video has {shown}.{v.unsent()}")}\ndone "answered"'
        if v.stage in ("ask", "panel") and not v.shuts and (box := await self._on_page(_ASK_FIELD, FIELD_ROLES)) and (line := self._bring(v, box)):
            v.stage = "panel"  # it is open, and its field is brought into view whole before it is clicked
            return line
        if v.stage == "ask" and await self._named(_ASK_FIELD, FIELD_ROLES):
            if hit := await self._at_rest(_ASK_FIELD):
                v.stage, v.spot = "type", hit[:2]
                return self._click(*hit[:2], self.ring.newest() or frame, "Ask a question")
            v.stage = "panel"  # it is still on its way, or went again
        if v.stage == "ask":
            if hit := await self._star():
                return await self._press_ask(v, hit, frame)
            if not v.screens:
                # The buttons are under the video. 20 December: scrolled down by
                # an earlier request, a "Share" further down passed for that row.
                v.screens = 1
                if not ((box := await self._on_page(_ASK)) and box["y"] > 0 and (line := self._bring(v, box))):
                    return self._scroll(-9000)
                return line
            where = await self._ask_comes()  # a page that is still loading
            if where == "here" and (hit := await self._star()):
                return await self._press_ask(v, hit, frame)
            if where and (box := await self._on_page(_ASK)) and (line := self._bring(v, box)):
                return line  # theater mode: the row of buttons is below the screen
            if where and v.downs < PANEL_SCROLLS:
                return self._to_panel(v)
            if self._stopping():
                return ""
            if v.named:
                return self._not_asked(v, "I see an Ask button on this page, but could not get to it, so I asked nothing." if where else "This video has no Ask button, so I could not ask there.")
            # No Ask button: the transcript. The three dots beside it are left alone: in none of the
            # runs was Ask in their menu, and what is there is Report (the owner, 21 December).
            v.stage, v.screens = "transcript", 0
        if v.stage == "panel":

            async def there():
                if hit := await self._named(_ASK_FIELD, FIELD_ROLES):
                    return hit
                return "below" if await self._panel_open() else None

            if v.shuts:  # it was open, so that press closed it: pressed again below
                v.shuts = False

                async def settled():
                    return "closed" if (now := await there()) is None else now if now != "below" else None

                hit = await self._until(settled, 1.5) or "below"
            else:
                hit = await self._until(there, 4.0)
            if hit == "below":  # it may only be about to come: once more
                hit = await self._until(lambda: self._named(_ASK_FIELD, FIELD_ROLES), 1.2) or hit
            if hit == "below" and v.kind == "summary" and v.downs:
                hit = await self._ready_in_panel() or hit  # its field does not show, and the panel has the question ready
            if hit and hit not in ("below", "closed") and _READY_SUM.fullmatch(hit[2]):
                read = await self.page_text() if self.page_text is not None else None
                v.before, v.buttons, v.stage, v.asked = read[0] if read else [], read[1] if read else [], "read", True
                v.question = " ".join(hit[2].split())
                self._fresh_step()
                return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
            if hit and hit not in ("below", "closed") and (hit := await self._at_rest(_ASK_FIELD)):
                v.stage, v.spot = "type", hit[:2]
                return self._click(*hit[:2], self.ring.newest() or frame, "Ask a question")
            if self._stopping():
                return ""
            if hit == "below" and v.downs < PANEL_SCROLLS:
                self._log("ask_panel_below", ask_y=v.ask_y, scrolls=v.downs)
                return self._to_panel(v)
            if v.presses < ASK_PRESSES and (hit != "below" or self.whole_page is not None) and (ask := await self._star()):
                return await self._press_ask(v, ask, frame)
            if v.presses < ASK_PRESSES and (box := await self._on_page(_ASK)) and (line := self._bring(v, box)):
                v.stage = "ask"  # back at the button, which opens the panel anew
                return line
            if v.named:
                return self._not_asked(v, "I pressed Ask, but its panel did not open, so I asked nothing.")
            v.stage, v.screens = "transcript", 0
            if v.down:
                v.down = 0
                return self._scroll(-9000)
        if v.stage == "type":
            keys = await self._has_keys()
            read = await self._read_page() if hasattr(self, "_read_page") else ""
            if read and not pages.on_a_video(read):
                v.stage = "over"
                self._log("ask_left_the_page")
                return f"say {quote('Another page opened instead of the Ask panel, so I typed nothing.')}"
        if v.stage == "type" and not keys and not self._stopping() and (box := await self._on_page(_ASK_FIELD, FIELD_ROLES)) and (line := self._bring(v, box)):
            v.stage = "panel"  # it was not whole in view: then the click may have gone beside it
            return line
        if v.stage == "type" and not keys:
            # 26 December, Safari: the page was still moving, the click missed the field, and the question went to the page,
            # where each letter is a shortcut of the player.
            if self._stopping():
                return ""
            hit = await self._named(_ASK_FIELD, FIELD_ROLES)
            elsewhere = getattr(self, "resting_focus", lambda: None)() is not None
            if elsewhere or not hit or max(abs(a - b) for a, b in zip(hit, v.spot, strict=False)) > 6:
                if hit and v.tries < 2:
                    v.tries, v.spot = v.tries + 1, hit[:2]
                    self._fresh_step()
                    return self._click(*hit[:2], self.ring.newest() or frame, "Ask a question")
                if v.presses < ASK_PRESSES and self.whole_page is not None and (ask := await self._star()):
                    v.tries = 0
                    return await self._press_ask(v, ask, frame)  # the panel anew
                if v.named:
                    return self._not_asked(v, "I could not get the cursor into the Ask panel, so I typed nothing.")
                v.stage, v.screens = "transcript", 0
        if v.stage == "type":
            read = await self.page_text() if self.page_text is not None else None
            v.before, v.buttons, v.stage, v.asked = read[0] if read else [], read[1] if read else [], "read", True
            v.links, left = await self._panel_links(v), await self._left_in_field()
            self._fresh_step()
            return "press cmd+a\n" * left + f"type {quote(v.question)}\npress return"
        if v.stage == "read":
            said = self.panel_heard = await self._gemini_says(v)
            self._log("gemini", words=len(said.split()))
            if self._stopping():
                return ""
            if v.naming:
                if name := thing_asks.said_name(said) or thing_asks.name_in(said, v.naming.noun):
                    return await self._look_the_thing_up(v, v.naming, name)
                v.stage = "over"
                told = f"{v.panel_said} {thing_asks.no_name(v.naming)}".strip()
                return "\n".join([*await self._up_to_player(v), f"answer {quote(told)}", 'done "answered"'])
            if v.kind == "question" and not v.note and not v.named and self.look_up_thing is not None and said:  # named: only the panel
                if (fact := thing_asks.wanted(v.question)) and thing_asks.missing(fact, said):
                    return await self._name_from_panel(v, fact, said, frame)
            if v.kind == "moment" and va.first_time(said) is None and not v.looked and not says_absent(said):
                # 20 December: Gemini showed the time, and the page's text did not have it. The picture does.
                said = await va.read_answer(self.provider, self.ring.newest() or frame, v.question) or said
                if self._stopping():
                    return ""
            if v.kind == "moment" and says_absent(said):
                # The owner, 26 December: "if the ask panel says explicitly 'not in video' don't go looking through the transcript".
                v.stage = "over"
                self._log("gemini_absent")
                told = "That is not in this video, YouTube's Ask says."
                return "\n".join([*await self._up_to_player(v), f"answer {quote(told + v.unsent())}", 'done "answered"'])
            if said and (lines := await self._video_says(v, said, frame, gemini=True)):
                return lines
            v.stage, v.screens = "transcript", 0  # for a moment: Gemini gave no time
        if v.stage == "linked":
            # 26 December, Zen: a scroll 0.1 s after that click took it back, and "Skipped to 10:33" was said of a video at 0:03.
            await asyncio.sleep(0.4)
            v.stage, up = "landed", await self._up_to_player(v)
            self._fresh_step()
            return "\n".join([*up, self._over_the_video()])
        if v.stage == "landed":
            now = None

            async def is_there():
                nonlocal now
                self._reading = None
                now = video_at(await self._controls_now(self.ring.newest() or frame))
                return now is not None and -3 <= now[0] - v.at <= 12

            there = await self._until(is_there, 2.0)
            if self._stopping():
                return ""
            if now is None and not v.up:  # the page moved: back up to the player, and look again
                v.up = True
                self._fresh_step()
                return "\n".join([self._to_the_top(False), self._over_the_video()])
            v.stage = "over"
            if there:
                return f"done {quote(Skip(v.at).words())}"
            if now is None:
                return f"say {quote(f'I clicked {clock(v.at)} in the Ask panel, but could not see the player to check it.')}"
            self._log("link_missed", goal=v.at)
            self._fresh_step()
            return await self._skip_keys(Skip(v.at), frame, True, [])
        if v.stage == "back":
            return await self._have_transcript(v, v.said, frame)
        if v.stage == "transcript":
            await self._does("Looking for the transcript")
            if said := await self._transcript_there():
                return await self._have_transcript(v, said, frame)
            if hit := await self._named(_TRANSCRIPT):
                v.stage, v.moved = "lines", True  # the page goes to it by itself, in a narrow window
                return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
            if v.opened and not v.unfolded and await self._until(self._unfolded, 1.5):
                v.unfolded = True
                if hit := await self._until(lambda: self._named(_TRANSCRIPT), 0.5):
                    v.stage, v.moved = "lines", True
                    return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
            if not v.unfolded and v.opened < 3 and (hit := await self._more_of_it()):
                v.opened += 1
                self._log("description", press=v.opened, x=hit[0], y=hit[1])
                return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
            if v.unfolded and not v.listed:
                await self._unfolded()  # it may have come a moment later
            # Far down a long description: the page says where its button is, so one scroll goes there, not six or seven
            # towards it. Twice at most, and not again when the page did not move.
            if v.jumps < 2 and (box := await self._on_page(_TRANSCRIPT)) and (dy := self._off_by(box)) and abs(box["y"] - v.button_at) >= 4:
                v.jumps, v.button_at, v.moved = v.jumps + 1, box["y"], True
                self._log("transcript_below", y=box["y"], dy=dy)
                return self._scroll(dy)
            if v.screens < (LISTED_SCREENS if v.listed else UNLISTED_SCREENS if v.unfolded else TRANSCRIPT_SCREENS):
                v.screens, v.moved = v.screens + 1, True
                # Shorter towards a button that is there: 800 of 1000 could carry it under the bar at the top of the page.
                return self._scroll(self._stride(HUNT_SCROLL if v.listed else READ_SCROLL))
            return self._no_transcript(v)
        await self._does("Reading the transcript")
        if said := await self._until(self._transcript_there, 8.0 if v.again or v.tab else 4.0):
            return await self._have_transcript(v, said, frame)
        if not v.again and not v.tab and not self._stopping():
            # 23 December: an advert below the video opened or went as the button was pressed, and the press fell beside it.
            v.again = True
            self._reading = None  # where it is now
            if hit := await self._named(_TRANSCRIPT):
                return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
            if said := await self._until(self._transcript_there, 4.0):
                return await self._have_transcript(v, said, frame)
        if not v.tab and (hit := await self._named(re.compile(r"\W*transcript\W*", re.I))):
            v.tab = True
            return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
        return "" if self._stopping() else self._no_transcript(v)

    async def _press_ask(self, v: va.VideoAsk, hit: tuple[int, int, str], frame: Frame) -> str:
        """The star under the video. It opens the panel, and closes an open one:
        with an open panel whose field is not in sight it is pressed twice, so
        that the panel is there anew (the owner, 21 December)."""
        v.shuts = await self._panel_open()
        v.downs = v.downs if v.presses else 0  # those were to the button
        v.stage, v.presses, v.ask_y = "panel", v.presses + 1, round(hit[1] * 1000 / frame.height)
        v.brings, v.stood = 0, 10**6
        self._log("ask_pressed", presses=v.presses, was_open=v.shuts)
        return self._click(*hit[:2], self.ring.newest() or frame, hit[2])

    async def _panel_open(self) -> bool:
        """The Ask panel is open somewhere in the window, also below the screen."""
        read = await self.page_text() if self.page_text is not None else None
        return bool(read) and (any(_PANEL.search(" ".join(t.split())) for t in read[0]) or any(_READY.fullmatch(" ".join(b.split())) for b in read[1]))

    def _to_panel(self, v: va.VideoAsk) -> str:
        """In theater mode the video fills the screen, and the Ask panel opens
        below it. The owner, 21 December: Ask was pressed, and its field never
        used. The scroll after the Ask button was seen brings it near the top."""
        dy = max(300, v.ask_y - 300)
        v.down, v.downs, v.ask_y = v.down + dy, v.downs + 1, 0
        return self._scroll(dy)

    async def _skip_keys(self, skip: Skip, frame: Frame, away: bool = False, back: list[str] | tuple = ()) -> str:
        """The keys for `skip`, then `back` (the way back to the video). Without its last line when the video's
        own bar can say where it went: `_skip_checked` looks at it in the next turn."""
        lines, tab, end = skip.lines(), ["press tab"] * away, f"done {quote(skip.words())}"
        if away and pressed(lines):  # out of the Ask panel's field, to where the arrows and "m" reach the player
            seen = self.ring.newest() or frame
            if spot := empty_spot(await self._controls_now(seen) or [], self._windows()):
                tab = [self._click(*spot, seen, "empty space")]
        at = await self._video_bar(frame) if pressed(lines) else None
        if isinstance(at, str):  # the ad's own Skip button, then this again
            self._skip_due = skip, away, back
            return at
        if at == (0, 0):
            return f"say {quote('An ad is playing. Ask me again when the video starts.')}"
        if skip.by and at and not self._bar_awake and (place := seek_bar(await self._controls_now(self.ring.newest() or frame))):
            # 23 December: once the player hides its buttons, its bar stands still (0:02 for half a minute). Two small
            # moves of the pointer over the video wake it; one does not.
            self._skip_due, self._bar_awake = (skip, away, back), True
            return self._wake_bar(place, frame)
        if at is None or skip.middle:
            return "\n".join([*tab, *lines, *back, end])
        goal = at[0] + skip.seconds if skip.by else skip.seconds
        if goal >= at[1] > 0:
            return "\n".join([*back, f"say {quote(f'This video ends at {clock(at[1])}.')}"])
        base = at[0] if skip.by else 0
        lines = first_keys(lines, base, at[1])
        self._landing = Landing(max(0, goal), base, pressed(lines), end, at[1], time.monotonic(), seen=at[0])
        return "\n".join([*tab, *lines, *back])

    def _wake_bar(self, place: dict, frame: Frame | None) -> str:
        """Two small moves of the pointer over the video whose bar is at `place`."""
        frame = self.ring.newest() or frame
        w, h = (frame.width, frame.height) if frame is not None else (1000, 1000)
        x, y = place["x"] + place["w"] // 2, max(1, place["y"] - place["w"] // 4)
        x, y = round(x * 1000 / w), round(y * 1000 / h)
        return f"move {x} {y}\nwait 90\nmove {x + 4} {y + 2}\nwait 60"

    async def _video_bar(self, frame: Frame, length: int = 0) -> tuple[int, int] | str | None:
        """Where the video is and how long, by its own bar; None when the page has none. An ad has a bar as well (23
        December: "This video ends at 0:05"): it is waited for, and (0, 0) stands for one that goes on.
        A line is the click on its Skip button. `length`: that of the video, when it is known."""
        until, waited = time.monotonic() + AD_S, False
        while True:
            self._reading = None
            controls = await self._controls_now(self.ring.newest() or frame)
            at = video_at(controls)
            ad = player_shows(controls) == "ad" or at is not None and length and abs(at[1] - length) > 2
            if not ad or self._stopping():
                return at
            await self._does("Waiting for the ad to end")
            if not waited:
                self._log("skip_ad", at=at)
            if (spot := skip_ad_button(controls)) and self._ads_skipped < 3:
                self._ads_skipped += 1
                return f'click {spot[0]} {spot[1]} "Skip ad"'
            if time.monotonic() > until:
                return 0, 0
            waited = True
            await asyncio.sleep(0.8)

    async def _skip_checked(self, frame: Frame) -> str:
        """After the keys of a skip: the rest of the way, or "done"."""
        written = await self._skip_rest(frame)
        return await self._finish(self._asks, written, frame) if written else written

    async def _skip_rest(self, frame: Frame) -> str:
        if self._skip_due is not None:
            await self._does("Skipping in the video")
            (skip, away, back), self._skip_due = self._skip_due, None
            await asyncio.sleep(0.1)
            return await self._skip_keys(skip, frame, away, back)
        if (it := self._landing) is None:
            return ""
        await self._does("Skipping in the video")
        await asyncio.sleep(0.25)  # the bar follows the keys
        asked = time.monotonic()
        at = await self._video_bar(frame, it.length)
        if isinstance(at, str):
            return at
        if at == (0, 0):  # the skip itself was done: the video goes on there after the ad
            self._landing = None
            return it.end
        if at is None and not it.up:
            # The bar was there before the keys. 26 December: Tab, on the way out of Ask's field, took Safari far down the
            # page, and "Skipped to 10:33" was said of a video that stood at 9:10.
            it.up = True
            self._fresh_step()
            return self._to_the_top(False)
        if at is None:
            return self._unchecked(it)
        it.since += max(0.0, time.monotonic() - asked - 0.5)  # an ad holds the video
        passed = min(time.monotonic() - it.since, 5.0)  # it may have played on
        moved = at[0] - it.base
        speed = it.speed or key_speed(moved - passed / 2 * (moved > 0), it.asked)
        off = it.goal - at[0]
        self._log("skip_landed", at=at[0], goal=it.goal, asked=it.asked, speed=speed)
        # 26 December, Zen: the bar stands still while the player hides its controls. The keys that put the skip right were
        # pressed a second time for that, and the video was 80 seconds too far on.
        there = -2 - passed * (speed or 1) <= off <= 2
        if not it.tries and (at[0] == it.seen or not there and 0 < at[0] - it.seen <= 2 * passed + 1):
            # No more than it played on by itself: the keys were lost, or the bar stands still. From 6:40, "skip to 10:00" was
            # put right to 13:35 that way, and called 10:00.
            if not it.woke and (place := seek_bar(await self._controls_now(self.ring.newest() or frame))):
                it.woke = True
                return self._wake_bar(place, frame)
            if not there:
                return self._unchecked(it)
        still = it.tries > 0 and at[0] == it.seen
        if speed is None and not there or still and it.woke:
            return self._unchecked(it)
        if still or it.tries >= 2 or there:
            self._landing = None
            return it.end
        if not (keys := keys_left(off, speed)):
            self._landing = None
            return it.end
        it.speed, it.tries, it.seen = speed, it.tries + 1, at[0]
        return "\n".join(keys)

    def _unchecked(self, it: Landing) -> str:
        """The keys were pressed, and nothing tells where the video is."""
        self._landing = None
        self._log("skip_unchecked", goal=it.goal)
        return f"say {quote('I pressed the keys for the skip, but I could not check where the video is now.')}"

    async def _up_to_player(self, v: va.VideoAsk) -> list[str]:
        """After a skip that Gemini told of: back to where the player is seen whole. 25 December, the owner: "didn't scroll up
        after asking it to show me". The page had moved by itself when the panel opened."""
        if back := self._back_to_video(v):
            return [*back[:-1], self._to_the_top(False)]
        return [] if await self._player_shows() else [self._to_the_top(False)]

    def _over_the_video(self) -> str:
        """The pointer on the player: its bar stands still while the controls are hidden."""
        frame, wins = self.ring.newest(), self._windows()
        x, y, w, h = wins[0] if wins else (0, 0, frame.width, frame.height)
        return f"move {round((x + 0.35 * w) * 1000 / frame.width)} {round((max(0, y) + 0.45 * h) * 1000 / frame.height)}"

    def _back_to_video(self, v: va.VideoAsk) -> list[str]:
        down, v.down = v.down, 0
        return [self._scroll(-down)] if down else []

    async def _time_in_panel(self, at: int) -> tuple[int, int, str] | None:
        """Gemini's button or link for that time: in the Ask panel, above its field."""
        frame = self.ring.newest()
        field = await self._named(_ASK_FIELD, FIELD_ROLES)
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        if field is None or not controls:
            return None
        found = []
        for el in controls:
            name = " ".join(name_of(el).split())
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            if (
                el.get("role") in ("AXButton", "AXLink") and _usable(el) and len(name) <= 40 and at in (va.first_time(name), va.link_time(el))
                and 0 < y < field[1] and abs(x - field[0]) < 0.25 * frame.width and not covered(el, x, y, controls, frame.height)
            ):  # fmt: skip
                found.append((y, x, name))
        if not found:
            return None
        y, x, name = max(found)  # the newest answer is the lowest
        return x, y, name

    async def _gemini_says(self, v: va.VideoAsk) -> str:
        """The answer, once it has stopped growing."""
        began = since = time.monotonic()
        until, last, arrived, missed = began + GEMINI_WAIT_S, "", False, 0
        if getattr(self.provider, "small_pictures", False) and self.provider.brief and v.kind == "question" and not v.note and not in_short.sums_up(v.question):
            self._waking = asyncio.create_task(in_short.wake(self.provider))  # it will be wanted for the short version
        while self.page_text is not None and time.monotonic() < until and not self._stopping():
            read = await self.page_text()
            if read is None:
                if (missed := missed + 1) > 3:
                    break
                await asyncio.sleep(0.5)  # one look that failed says nothing of the answer
                continue
            missed = 0
            arrived = arrived or va.stands_there(read[0], v.question)
            if not arrived and time.monotonic() - began > 10.0:
                break  # it never got there
            said, times = va.gemini_answer(read[0], v.question, v.before), []
            if v.kind == "moment" and (times := va.new_times(read[1], v.buttons)):
                said = f"{said} {' '.join(times)}".strip()  # 20 December: the answer was only a button, "1:14"
            elif v.kind == "moment" and va.first_time(said) is None and self.ring.newest() is not None:
                times = await self._panel_links(v)
                said = f"{said} {' '.join(times)}".strip()
            if said != last:
                last, since = said, time.monotonic()
            elif said and va.failed(said) and time.monotonic() - since >= 1.5:
                v.looked = True
                self._log("gemini_failed")
                return ""
            # A time that the panel has made into a link is whole, and the first one is what is skipped to: one look more is enough.
            elif said and time.monotonic() - since >= (0.5 if times else 3.0 if va.wants_list(v.question) else 1.5 if v.kind != "moment" or va.first_time(said) is not None or says_absent(said) else 6.0):
                return said  # 26 December: one word stood there while Ask was at it, and passed for an answer without a time
            await asyncio.sleep(0.5)
        if last or self._stopping():
            return "" if va.failed(last) else last
        v.looked = True
        said = await va.read_answer(self.provider, self.ring.newest(), v.question)
        return "" if va.failed(said) else said

    async def _panel_links(self, v: va.VideoAsk) -> list[str]:
        """The times that are links in Ask's panel, over its field."""
        self._reading = None
        controls = await self._controls_now(self.ring.newest()) or []
        field = await self._named(_ASK_FIELD, FIELD_ROLES)
        return va.linked_times(controls, v.question, field[1] if field else 10**6, v.links)

    async def _left_in_field(self) -> bool:
        """Something stands in Ask's field already, as when a task was stopped after it had typed."""
        said = next((str(el.get("value") or "") for el in await self._controls_now(self.ring.newest()) or [] if el.get("role") in FIELD_ROLES and _ASK_FIELD.fullmatch(name_of(el).strip())), "")
        return bool(said.strip()) and not _ASK_FIELD.fullmatch(said.strip())

    async def _have_transcript(self, v: va.VideoAsk, said: list[tuple[int, str]], frame: Frame) -> str:
        """The transcript is read as text: nobody looks at it. The owner, 23 December: the skip went to the right place,
        and the page stayed at the transcript. So first back up to the player, then its lines are gone through."""
        await self._does("Reading the transcript")
        v.stage, v.said = "back", said
        if v.moved and v.ups < 2 and (not v.ups or not await self._until(self._player_shows, 1.2)) and not self._stopping():
            if v.reading is None:  # the model reads the text while the page goes back up: neither needs the other
                v.reading = asyncio.create_task(va.from_transcript(self.provider, said, v, self._stopping))
            v.ups += 1
            self._screens += 1  # a turn more
            return self._to_the_top(v.ups == 1)
        v.moved = False
        return await self._from_transcript(v, said, frame)

    async def _player_shows(self) -> bool:
        """The player's bar is on the screen, with room for the picture above it."""
        self._reading = None
        if (frame := self.ring.newest()) is None:
            return False
        bar, wins = seek_bar(await self._controls_now(frame)), self._windows()
        return bool(bar) and bar["y"] - (max(0, wins[0][1]) if wins else 0) >= 0.45 * bar["w"]

    def _to_the_top(self, beside: bool = True) -> str:
        """All the way up. `beside`: with the pointer in the page's right margin, as the list of the transcript would
        take the scroll for itself."""
        line, wins, frame = self._scroll(-9000), self._windows(), self.ring.newest()
        if not (beside and wins and frame is not None):
            return line
        x, y, w, h = wins[0]
        right, bottom = min(frame.width, x + w), min(frame.height, y + h)
        return f"scroll {round((right - 12) * 1000 / frame.width)} {round((max(0, y) + 0.55 * (bottom - max(0, y))) * 1000 / frame.height)} 0 -9000"

    async def _from_transcript(self, v: va.VideoAsk, said: list[tuple[int, str]], frame: Frame) -> str:
        await self._does({"summary": "Writing the summary", "moment": "Looking for that part of the video"}.get(v.kind, "Working out the answer"))
        if v.kind != "moment" and not v.note and not v.down:
            await self._answers_only()
        reading, v.reading = v.reading, None
        text = await (reading or va.from_transcript(self.provider, said, v, self._stopping))
        self._log("from_transcript", lines=len(said), found=bool(text))
        if self._stopping():
            return ""
        if text and (lines := await self._video_says(v, text, frame)):
            # 20 December: the owner could not tell whether the transcript was read to its end.
            last = said[-1][0]
            read = f"from the transcript, 0:00 to {last // 60}:{last % 60:02}, {len(said)} lines" + (
                ", in parts" if len(said) and va.PARTS < len(va.parts_of([w + " " for _, w in said])) else ""
            )
            return (
                lines.replace('done "answered"', f"done {quote('Answered ' + read)}") if v.kind != "moment" else lines
            )
        v.stage = "over"
        if v.kind == "question" and not v.note and self.look_up_thing is not None and (fact := thing_asks.wanted(v.question)) and (name := self._name_before(fact)):
            return await self._look_the_thing_up(v, fact, name)
        shown = (
            "I read the transcript, but did not find that in this video."
            if v.kind != "summary"
            else "I read the transcript, but could not summarize it. Try again."
        )
        return f'answer {quote(shown + v.unsent())}\ndone "answered"'

    def _no_transcript(self, v: va.VideoAsk) -> str:
        v.stage = "over"
        shown = (
            "Gemini gave no answer, and this video has no transcript to read."
            if v.asked
            else "This video has no Ask button and no transcript, so I cannot tell what is said in it."
            if v.unfolded or v.listed
            else "This video has no Ask button, and I could not open its description, where the transcript is."
        )
        back = f"{self._to_the_top()}\n" if v.moved else ""  # not left somewhere below the video
        return f'{back}answer {quote(shown + v.unsent())}\ndone "answered"'

    async def _video_says(self, v: va.VideoAsk, said: str, frame: Frame, gemini: bool = False) -> str:
        """To the user, into a new note, or to that moment of the video.
        Gemini's summary is in its panel already: the owner asked for no second one."""
        if v.kind == "moment":
            at = va.first_time(said)
            lines = Skip(at).lines() if at is not None else []
            if not lines:
                return ""
            v.stage = "over"
            if gemini and (hit := await self._time_in_panel(at)):
                # Gemini's own time: a click on it goes exactly there (the owner, 20 December).
                v.stage, v.at = "linked", at
                return self._click(*hit[:2], self.ring.newest() or frame, hit[2])
            self._fresh_step()
            # In the field of the panel the keys would be letters.
            away = bool(v.asked or self._in_text_field())
            return await self._skip_keys(Skip(at), frame, away, await self._up_to_player(v) if gemini else self._back_to_video(v))
        self.kept_text = said  # for "put this summary into a new note", also when this task is stopped
        if gemini and v.kind == "summary" and not v.note:
            v.stage = "over"
            self.answer = said  # the user has it, in the panel; a follow-up is about it
            return f"done {quote(f'{GEMINI_SUMMED}.{v.unsent()}' if v.sends else GEMINI_SUMMED)}"
        if gemini and not v.note:
            return await self._from_panel(v, said)
        await self._does("Writing the note" if v.note else "")
        title = await open_title(self.provider, frame) if v.note else ""
        v.stage = "over"
        if not v.note:
            return "\n".join([*self._back_to_video(v), f"answer {quote(va.short(said, 3500 if va.wants_list(v.question) else 1500) + v.unsent())}", 'done "answered"'])
        text = f"{title}\n{va.short(said, 3500 if va.wants_list(v.question) else 1500)}" if title else va.short(said, 3500 if va.wants_list(v.question) else 1500)
        if getattr(self.gate, "confirmations", True):
            text = text.replace("\n- ", "; ").replace("\n", "; ")  # a line break counts as Return, which asks first
        self._fresh_step()
        return "\n".join(['open "Notes"', "press cmd+n", *type_lines(text), f"done {quote('Saved in a new note' + ('.' + v.unsent() if v.sends else ''))}"])

    async def _from_panel(self, v: va.VideoAsk, said: str) -> str:
        """The owner, 28 December: the panel has the whole answer, so the bubble has one short sentence of it, and the page goes
        back up to the video. What is of use only whole stays in the panel: the bubble says so, and the page stays there."""
        v.stage = "over"
        text, how = ("", "panel") if in_short.stays(v.question, said) else (in_short.copied(said), "copied")
        if not text and how != "panel":
            text, how = await in_short.in_short(self.provider, v.question, said)
        self._log("ask_in_short", how=how or "panel", words=len(said.split()), short=len(text.split()))
        if self._stopping():
            return ""
        if not text:
            self.answer = said  # the user has it, in the panel; a follow-up is about it
            over = GEMINI_SUMMED if in_short.sums_up(v.question) else GEMINI_ANSWERED
            return f"done {quote(f'{over}.{v.unsent()}' if v.sends else over)}"
        return "\n".join([*await self._up_to_player(v), f"answer {quote(text + v.unsent())}", 'done "answered"'])

    # ----------------------------------------------- one problem on the screen
    async def _about_open_page(self, turn: int) -> str:
        """ "Summarize this page", "find the word whiskers on this page": from the text of the window in front (page_asks.py)."""
        if turn != 1 or self.page_text is None or self.cfg.dry_run or self.cfg.guide or getattr(self, "revising", False) or (ask := page_asks.asked(self.task)) is None:
            return ""
        if not ask.named and pages.on_a_video(await self._read_page()):
            return ""  # "give me the gist", beside a video
        await self._does("Looking for it on the page" if ask.kind == "find" else "Reading the page")
        read = await self.page_text()
        written = self.document_text() if read and self.document_text is not None else ""
        texts = [t for t in (written.splitlines() if written else read[0]) if t.strip()] if read else []
        if self._stopping():
            return ""
        if ask.kind == "find":
            n = page_asks.times(ask.what, texts) if len(" ".join(texts).split()) >= ENOUGH_WORDS else -1
            if not n and ask.loose:  # "the refund policy", which it calls "Returns": what it says of that, else by eye
                ask = page_asks.PageAsk("question", self.task)
            elif not n:
                missing = f"\u201c{ask.what}\u201d is not on this page."
                return f'answer {quote(missing)}\ndone "answered"'
            else:
                there = f"Found \u201c{ask.what}\u201d" + (f" {n} times" if n > 1 else " once" if n == 1 else "")
                return f"press cmd+f\ntype {quote(ask.what)}\ndone {quote(there)}"
        if len(" ".join(texts).split()) < ENOUGH_WORDS:
            return ""  # a page of pictures, or one that is drawn: it is looked at
        await self._does("Writing the summary" if ask.kind == "summary" else "Working out the answer")
        said = await page_asks.answer(self.provider, ask, texts)
        return f'answer {quote(said)}\ndone "answered"' if said else ""

    async def _solve_shown(self, frame: Frame, turn: int) -> str:
        """ "Solve the question on the left side of my screen", with a solver
        that reads no pictures: the 4B writes the question out, the solver
        solves it, the user reads the answer. 21 December, 20:27: asked for
        the next step on the screen instead, gpt-oss clicked where nothing
        was, then called a tool of its own, and Ollama ended the request."""
        shots = self._problem_shots
        if turn != 1 and not shots or self.cfg.dry_run or self.cfg.guide or getattr(self, "revising", False):
            return ""
        if turn == 1 and (told := await self._tell_items(frame)):
            return told
        solver = next((p for p in (self.provider, self.solver) if getattr(p, "describes", False)), None)
        # "Pick the answer" where no question with choices is open: the answer in words is better than none.
        if solver is None or not (
            ex.on_screen(self.task)
            or self._exam is None
            and not ex.relay_to(self.task)
            and ex.exam_request(self.task) == (1, False)
            and ex.picks_one(self.task)
        ):
            return ""
        area = await self._problem_area(frame)
        if shots:
            frame = await self._new_frame(shots[-1], 1.5, lambda a, b: not ex.moved(a, b, area))
        ended = bool(shots) and not ex.moved(shots[-1], frame, area)
        if not ended:
            shots.append(frame)
        # Lettered choices and no Submit yet: others are below. Two of five graphs on the screen, gpt-oss took one of those.
        below = (
            not ended
            and len(shots) < 3
            and bool(await self._choices_shown(None, frame, area))
            and await self._goes_on_below(None, frame, area)
        )
        await self._does("Reading the problem" if below else "Working out the answer")
        said = "MORE" if below else await ex.solve_shown(solver, [_part(f, area)[0] for f in shots], self.task)
        if ended and said == "MORE":
            said = ""
        self._log("problem_shown", screens=len(shots), solved=bool(said) and said != "MORE")
        k = area or (0, 0, frame.width, frame.height)
        x, y = round((k[0] + k[2] / 2) * 1000 / frame.width), round((k[1] + k[3] / 2) * 1000 / frame.height)
        if said == "MORE" and not ended and len(shots) < 3:
            self._fresh_step()
            return f"scroll {x} {y} 0 {self._stride(READ_SCROLL)}"
        back = f"scroll {x} {y} 0 {-self._stride(READ_SCROLL) * (len(shots) - 1 + ended)}\n" if len(shots) > 1 or ended else ""
        self._problem_shots = []
        if said in ("", "MORE"):
            words = (
                "I could not see the whole problem."
                if said or ended
                else "I could not solve the problem on the screen. Try again."
            )
            return f'{back}answer {quote(words)}\ndone "answered"'
        return f'{back}answer {quote(said)}\ndone "answered"'

    async def _tell_items(self, frame: Frame) -> str:
        """ "Tell me the answer to question 4": solved from the page's own words, when it has them all on the screen.
        "" for everything else: then the screen is read as a picture."""
        if not ex.on_screen(self.task) or _WANTS_HOW.search(self.task) or self._named_chat or not is_browser(self.frontmost_app()):
            return ""
        items, controls = await self._items_now(frame)
        if wanted := ex.numbered(self.task):
            items = [it for it in items if it.number in wanted]
            if sorted(it.number for it in items) != sorted(wanted):
                return ""
        elif len(items) > 1 and not _SEVERAL.search(self.task):
            return ""
        if not items or len(items) > AT_ONCE or lettered(items) or any(it.pictured or self._cut_below(it, controls, frame) for it in items):
            return ""
        await self._does("Working out the answer")
        found = await solve(self.solver or self.provider, items, None)
        self._log("told_from_page", asked=len(items), answered=len(found))
        if len(found) < len(items) or any(a == ["MORE"] for a, _ in found.values()):
            return ""
        rows = []
        for i, it in enumerate(items):
            answer, why = found[i]
            texts = [it.choices[ord(a) - 65][0] for a in answer if len(a) == 1 and a.isalpha() and ord(a) - 65 < len(it.choices)] if it.choices else []
            head = f"Question {it.number or i + 1}: " if len(items) > 1 or it.number else ""
            rows.append(f"{head}{' and '.join(ex.plain_maths(t) for t in texts or answer)}." + (f"\n{ex.plain_maths(why)}" if why else ""))
        return f"answer {quote(chr(10).join(rows) if len(rows) == 1 else (chr(10) * 2).join(rows))}\ndone \"answered\""

    async def _problem_area(self, frame: Frame) -> tuple[int, int, int, int] | None:
        """Where on the screen the problem is: beside an open chat, or in the
        window on the side that the user names. None: all of it."""
        return await self._exam_area(None, frame) or self._side_area(frame)

    def _side_area(self, frame: Frame) -> tuple[int, int, int, int] | None:
        """The window on the side of the screen that the user names."""
        side = re.search(r"\b(left|right)\b(?! (?:answers?|choices?|options?|ones?|solutions?|letters?|away|now)\b)", self.task, re.I)
        wins = self._windows()
        if side is None or len(wins) < 2:
            return None
        x, y, w, h = (min if side[1].lower() == "left" else max)(wins, key=lambda r: r[0] + r[2] / 2)
        left, top = max(0, x), max(0, y)
        w, h = min(x + w, frame.width) - left, min(y + h, frame.height) - top
        return (left, top, w, h) if w >= 200 and h >= 150 else None

    async def _tabs_aside(self, frame: Frame) -> Frame:
        """Zen's tabs off the page (compact mode): they go when the pointer leaves them. Its box about an update holds
        them there: that is closed first, unless the user speaks of updates, or wants nothing clicked."""
        if self.cfg.guide or self.controls is None or engine(self.frontmost_app()) != "gecko":
            return frame
        if not re.search(r"\bupdat|\b(?:don.?t|do not|never|without) (?:click|touch|press)", self.task, re.I):
            wins = self._windows()
            if box := update_box(await self._controls_now(frame) or [], wins[0] if wins else None):
                line = parse_line(f'click {box["x"] + box["w"] // 2} {box["y"] + box["h"] // 2} "Dismiss"')
                if self._stopping() or not isinstance(line, Command):
                    return frame
                self._log("update_box_closed")
                if (await self.executor.execute(replace(line, raw=format_command(line)), self.ring.newest() or frame)).error:
                    return frame
                await asyncio.sleep(0.6)
                self._reading = None
                frame = self.ring.newest() or frame
        if not (edge := tabs_over_page(await self._controls_now(frame) or [])):
            return frame
        wins = self._windows()
        x, y, w, h = wins[0] if wins else (0, 0, frame.width, frame.height)
        right = min(x + w, frame.width)
        spot = max((edge + right) // 2, min(edge + 60, right - 30)), min(y + h, frame.height) - max(40, h // 8)
        self._log("tabs_over_page", edge=edge)
        for at in (spot, (spot[0] + 8, spot[1] - 4)):
            move = parse_line(f"move {at[0]} {at[1]}")
            if self._stopping() or not isinstance(move, Command):
                return frame
            if (await self.executor.execute(replace(move, raw=format_command(move)), self.ring.newest() or frame)).error:
                return frame
            await asyncio.sleep(0.05)
        for _ in range(6):
            await asyncio.sleep(0.25)
            self._reading = None
            frame = self.ring.newest() or frame
            if self._stopping() or not tabs_over_page(await self._controls_now(frame) or []):
                break
        return frame

    # --------------------------------------------------------------- an exam
    @staticmethod
    def _exam_doing(e: ex.Exam) -> str:
        """The stage in words: "Reading question 3 of 10"."""
        which = which_question(e, e.number)
        if e.stage in ("next", "moved"):
            return "Going to the next question" if which else ""
        return {
            "read": f"Reading {which}" if which else "",
            "picture": f"Showing the question to {e.via}",
            "wait": f"Waiting for {e.via}",
            "choose": "Choosing the answer",
            "submit": "Submitting the answer",
            "sent": "Checking the answer",
        }.get(e.stage, "")

    async def _work_exam(self, frame: Frame, turn: int) -> str:
        e = self._exam
        if e is None:
            if turn != 1 or not self._leads() or not is_browser(self.frontmost_app()):
                return ""
            if self.exam_left is not None:
                e = self._exam = self.exam_left  # the user answered what the page asked, or opened it again
                if e.stage == "asked":
                    e.stage, e.before = "sent", None
                elif (number := await self._question_number(frame, e)) is None:
                    return f"say {quote('Open the question that I should go on with, then say: go on.')}"
                else:
                    e.next_question(number or None)
                    e.done = [d for d in e.done if not number or d[0] != number]
            elif (asked := ex.exam_request(self.task)) is None:
                return ""
            else:
                e = ex.Exam(*asked, via=ex.relay_to(self.task), tell=ex.tells(self.task))
                if e.tell:
                    number = 0  # one problem, wherever it is from
                elif none := await self._no_questions_here():
                    return none  # the small model saw a question in a blog with comments, and scrolled on for more
                elif (number := await self._question_number(frame, e)) is None:
                    # 23 December: one look too early said no, and the model did the exam its own way: wrong. Look again.
                    frame = await self._new_frame(frame, 1.5)
                    if (number := await self._question_number(frame, e)) is None:
                        return ""  # no question is open: the model finds the way there
                e.number = number or None
                self._exam = e
                # A question is read from its top.
        for _ in range(12):  # looks that need no line of their own
            if self._stopping() or e.stage == "over":
                return ""
            if not e.via and (app := self.frontmost_app()) and not is_browser(app):
                return self._exam_over(e, f"I stopped, as {app} came in front of the page.")  # 23 December: its buttons were clicked
            await self._does(self._exam_doing(e))
            line = await getattr(self, f"_exam_{e.stage}")(e, self.ring.newest() or frame)
            if line is not None:
                return line
        return ""

    async def _no_questions_here(self) -> str:
        """29 December: "answer the questions on this page", on a page with none and nothing that leads to some, scrolled on for 90 s."""
        read = await self.page_text() if self.page_text is not None else None
        if not read or len(" ".join(read[0]).split()) < ENOUGH_WORDS or not ex.none_here(read[0]):
            return ""
        return f"answer {quote('I see no questions on this page. Open the quiz or the exercise, then ask again.')}\ndone \"answered\""

    def _exam_over(self, e: ex.Exam, end: str = "") -> str:
        e.stage = "over"
        self.answer = ""
        if not e.done:
            return f"say {quote(end or 'I could not solve the question on this page.')}"
        n = len(e.done)
        return f"answer {quote(ex.report(e, end))}\ndone {quote(f'Solved {n} question' + ('s' if n != 1 else ''))}"

    async def _exam_read(self, e: ex.Exam, frame: Frame) -> str | None:
        if e.via:
            return await self._exam_relay(e, frame)
        area = await self._exam_area(e, frame)
        # After a scroll any line at another place counts: a dark page with little on it looks the same on the whole.
        if not e.shots or (ex.moved(e.shots[-1], frame, area or self._on_view(frame)) if e.scrolled else not self._same_picture(e.shots[-1], frame)):
            e.shots.append(frame)
        e.stem = list(dict.fromkeys([*e.stem, *await self._question_stem(e, frame, area)]))
        shown = await self._choices_shown(e, frame, area)
        await self._keep_page(e, frame)
        if (
            (e.submits or e.long or shown and e.count == 1 or await self._more_choices(shown, frame))
            and e.scrolled < 2 * READ_SCROLL  # as far down as in a tall window, in smaller steps
            and await self._goes_on_below(e, frame, area)
        ):
            # 21 December, question 7: choices A to C were on the screen, the right one (E) below;
            # the solver took C as the best fit. Not all choices are on the screen: they go on below.
            # (Not in a run over many without submitting: on a worksheet the next question is below.)
            self._log("exam_more_below", number=e.number, screens=len(e.shots))
            e.scrolled += self._stride(READ_SCROLL)
            return await self._exam_scroll(e, frame, self._stride(READ_SCROLL))
        # Only the exam's window: a chat beside it has a question and an answer of its own.
        text = await self._plain_question(frame, area, e) if not e.tries else ""
        view = area or self._on_view(frame)  # not what else is on the screen
        await self._does(f"Working out {which_question(e, e.number).split(' of ')[0]}")
        found = await ex.solve_choice(self.solver or self.provider, [_part(f, view)[0] for f in e.shots], 280.0, 6000, text)
        self._log("exam_solved", number=e.number, choice=found[0] if found else "", screens=len(e.shots), own_words=bool(text))
        if found and found[0] == "MORE":
            if len(e.shots) >= 4:
                return self._exam_over(e, "I could not see the whole question.")
            e.scrolled += self._stride(READ_SCROLL)
            return await self._exam_scroll(e, frame, self._stride(READ_SCROLL))
        if found is None:
            e.tries += 1
            return (
                self._exam_over(e, f"I could not solve question {e.number or len(e.done) + 1}.")
                if e.tries > 1
                else None
            )
        (e.letter, e.text, e.why), e.tries, e.stage = found, 0, "choose"
        if e.scrolled and shown:
            # Back to the question and its first choices; from there the right one is found further down. 21 December,
            # 22:01: the page stayed down, with the question cut off and the choice behind the browser's bar.
            dy, e.scrolled, e.seen = -e.scrolled, 0, frame
            return await self._exam_scroll(e, frame, dy)
        return None

    async def _keep_page(self, e: ex.Exam, frame: Frame) -> None:
        """What the app lists of this part of the question, to put its words together when it is longer than the window."""
        now = [el for el in await self._controls_now(frame) or [] if _usable(el) or el.get("role") == "AXStaticText"]
        if not e.scrolled:
            e.pages = [now]  # from the top, also when it is read once more
        elif not e.pages or e.pages[-1] != now:
            e.pages.append(now)

    async def _plain_question(self, frame: Frame, area, e: ex.Exam | None = None) -> str:
        """The question in the page's own words, when it is plain writing and all of it is on the screen, or was on the
        screens that `e` has kept."""
        if area is None:
            windows = self._windows()
            area = tuple(windows[0]) if windows else (0, 0, frame.width, frame.height)
        if e is not None and len(e.pages) > 1:
            controls = ex.joined(e.pages)
            if controls:
                area = (area[0], area[1], area[2], max(area[3], max(el["y"] + el["h"] for el in controls) - area[1]))
        else:
            controls = [el for el in await self._controls_now(frame) or [] if _usable(el) or el.get("role") == "AXStaticText"]
        read = await self.page_text() if controls and self.page_text is not None else None
        return ex.plain_question(controls, area, read[0] if read else [])

    async def _exam_relay(self, e: ex.Exam, frame: Frame) -> str | None:
        """The question as text into the AI chat on the screen (Gemini), not
        solved here. With graphs or pictures, or longer than the screen, it
        goes there with screenshots too."""
        spot = await self._chat_field(e, frame)
        if spot is None and e.via == ex.SOME_CHAT and not e.tell:
            self._log("exam_no_chat", number=e.number)
            e.via = ""  # "the AI chatbot" named none, and none is on the screen: the solver works it out
            return None
        if spot is None:
            return self._exam_over(e, f"I found no field to write to {e.via}. Open it beside the question.")
        area = self._question_area(frame, spot)
        e.stem = list(dict.fromkeys([*e.stem, *await self._question_stem(e, frame, area)]))
        again, e.resend = e.resend, False  # the chat gave no answer: the same text again
        if again:
            # 22 December, 22:36: the guard against typing a text twice held it back, and Return went into an empty field.
            self._lost += [t for t in self._typed if e.asked and _letters(e.asked)[:40] in _letters(t.text)]
            self._fresh_step()
        # The 4B: right in 3 s, 4 of 4; the 27B lost a minus sign in 22 s. It sees only the exam: with the chat
        # beside it, question 4 was copied as question 3, from the chat's window (21 December, 19:45).
        ended = False
        if e.seen is not None:  # scrolled down for the rest of it
            seen, e.seen = e.seen, None
            frame = await self._new_frame(seen, 1.5, lambda a, b: not ex.moved(a, b, area))
            ended = not ex.moved(seen, frame, area)
            if not ended:
                e.parts.append(_part(frame, area)[0])
        look = _part(frame, area)[0]
        # Without waiting for the 4B, when the page's own words are all of it.
        own = ""
        if not (again or e.tell or e.tries):
            await self._keep_page(e, frame)
            own = await self._plain_question(frame, area, e)
        if own and not ended and await self._goes_on_below(e, frame, area):
            own = ""
            if area is not None and max(1, len(e.parts)) < COPY_SCREENS:
                # Plain writing so far, and it goes on: the rest of it first, without a copy of this part by the 4B.
                e.parts = e.parts or [look]
                e.seen, e.scrolled = frame, e.scrolled + self._stride(READ_SCROLL)
                self._log("exam_reads_on", number=e.number, screens=len(e.parts))
                return await self._exam_scroll(e, frame, self._stride(READ_SCROLL))
        text = (
            e.asked
            if again
            else own
            if own
            else e.copied  # the end of the page: all of it is copied
            if ended
            else await (
                ex.copy_problem(self.provider, look, self.task)
                if e.tell
                else ex.copy_question(self.provider, e.parts if len(e.parts) > 1 else look)
            )
        )
        self._log("exam_relay", via=e.via, copied=len(text), again=again, own_words=bool(own))
        if not text:
            e.tries += 1
            if e.tries < 2:
                return None
            if area is None:
                return self._exam_over(
                    e, f"I could not read question {e.number or len(e.done) + 1} to give it to {e.via}."
                )
            text = ex.NO_TEXT
        if not again:
            e.copied = text
            # The owner, 21 December: a question with a graph goes to the chat with a screenshot. 22 December: one in
            # words never does. When it goes on below, it is scrolled and copied again, from all its screens.
            e.figure = text == ex.NO_TEXT or ex.needs_picture(text) and not ex.cut_off(text)
            if (
                not e.figure and not ended and area is not None and len(e.parts) < COPY_SCREENS
                and (e.submits or e.long or not e.tell and ex.one_choice(text) or not e.tell and await self._more_choices(await self._choices_shown(e, frame, area), frame))
                and await self._goes_on_below(e, frame, area)
            ):  # fmt: skip
                e.parts = e.parts or [look]
                e.seen, e.scrolled = frame, e.scrolled + self._stride(READ_SCROLL)
                self._log("exam_copy_below", number=e.number, screens=len(e.parts))
                return await self._exam_scroll(e, frame, self._stride(READ_SCROLL))
        e.asked, e.tries, e.pictures, e.pasted, e.repasted = ex.only_words(text), 0, 0, None, False
        self._log("exam_relay_figure", sent=e.figure and area is not None)
        if e.figure and area is not None:
            e.stage = "picture"
            if e.scrolled:  # the figure was further down: the screenshots begin at the top
                dy, e.scrolled, e.seen = -e.scrolled, 0, frame
                return await self._exam_scroll(e, frame, dy)
            return await self._exam_picture(e, frame)
        return f"{self._into_chat(e, spot, frame)}\n{await self._exam_ask(e, frame)}"

    def _into_chat(self, e: ex.Exam, spot: tuple[int, int], frame: Frame, twice: bool = False) -> str:
        """A click into the chat's field; two, unless its window is known to
        be the front one: the first only brings it forward. 21 December,
        21:09: the first of three screenshots was pasted into nothing."""
        click = self._click(*spot, frame, f"Ask {e.via}")
        wins = self._windows()
        return click if wins and _inside(wins[0], *spot) and not twice else f"{click}\nwait 700\n{click}"

    async def _around_field(self, frame: Frame, spot: tuple[int, int]) -> tuple[tuple[int, int, int, int], int]:
        """The part of the chat where a pasted picture shows, and how many
        controls are there now."""
        win = next((r for r in self._windows() if _inside(r, *spot)), [0, 0, frame.width, frame.height])
        left, top = max(0, win[0], spot[0] - 380), max(0, win[1], spot[1] - 160)
        box = (
            left,
            top,
            min(win[0] + win[2], frame.width, spot[0] + 380) - left,
            min(win[1] + win[3], frame.height, spot[1] + 90) - top,
        )
        return box, sum(
            _usable(el) and _inside(box, el["x"] + el["w"] // 2, el["y"] + el["h"] // 2)
            for el in await self._controls_now(frame) or []
        )

    async def _chat_field(self, e: ex.Exam, frame: Frame) -> tuple[int, int] | None:
        """Where to write to the chat: by its name, else where it was, else as the 2B sees it."""
        if hit := await self._named(_CHAT_FIELD, FIELD_ROLES):
            e.field = hit[:2]
        elif e.field is None or e.stage != "picture":
            e.field = await find(self.eyes, f"the text field to write to {e.via}, at the bottom of its window", frame)
        return e.field

    async def _exam_picture(self, e: ex.Exam, frame: Frame) -> str | None:
        """A screenshot of the exam into the chat, then a look at whether it
        arrived there (once more if not), and the next screen of it, until Submit is on the screen or the page moves no further. Question 5
        of 21 December: five graphs, two and a half screens."""
        spot = await self._chat_field(e, frame)
        area = self._question_area(frame, spot) if spot else None
        if spot is None or area is None:
            return self._exam_over(e, f"I found no field to write to {e.via}.")
        box, controls = await self._around_field(frame, spot)
        again = False
        if e.pasted is not None:
            before, at, had = e.pasted
            e.pasted = None
            arrived = abs(spot[1] - at[1]) >= 8 or controls > had or ex.shows_more(before, frame, box)
            self._log("exam_pasted", picture=e.pictures, arrived=arrived, again=e.repasted)
            again = not arrived and not e.repasted
            if not again:
                # One problem that the user only wants to know: a worksheet has others below it.
                goes_on = not e.tell or e.pictures < 3 and ex.has_choices(e.copied)
                if goes_on and e.pictures < EXAM_SCREENS and await self._goes_on_below(e, frame, area):
                    e.seen, e.scrolled = frame, e.scrolled + self._stride(READ_SCROLL)
                    return await self._exam_scroll(e, frame, self._stride(READ_SCROLL))
                return f"{self._into_chat(e, spot, frame)}\n{await self._exam_ask(e, frame)}"
        elif e.seen is not None:
            frame = await self._new_frame(e.seen, 1.5, lambda a, b: not ex.moved(a, b, area))
            if not ex.moved(e.seen, frame, area):
                return f"{self._into_chat(e, spot, frame)}\n{await self._exam_ask(e, frame)}"  # the end of the page: that part is in the chat already
        e.pictures += not again
        e.repasted, e.pasted = again, (frame, spot, controls)
        x, y, w, h = area
        k = 1000 / frame.width, 1000 / frame.height
        copy = f"copy {round(x * k[0])} {round(y * k[1])} {round(w * k[0])} {round(h * k[1])}"
        return f"{copy}\n{self._into_chat(e, spot, frame, again)}\npress cmd+v\nwait 2500"  # the picture uploads before anything else

    async def _exam_ask(self, e: ex.Exam, frame: Frame) -> str:
        """The question typed into the chat and sent; then the page goes back
        up to its choices. One line: Return sends it, so no line breaks in it."""
        await self._does(f"Asking {e.via}")
        ask = ex.tell_line(self.task, ex.has_choices(e.copied)) if e.tell else ex.ASK_LINE
        lines = f"type {quote(e.asked + (ex.figure_line(e.pictures) if e.pictures else '') + ask)}\npress return"
        if e.scrolled:
            lines += f"\n{await self._exam_scroll(e, frame, -e.scrolled)}"
        e.stage, e.waited, e.scrolled, e.seen = "wait", time.monotonic(), 0, None
        return lines

    async def _still_in_field(self, e: ex.Exam) -> tuple[int, int] | None:
        """Where the chat's field is, when the question still stands in it: Return did not send it."""
        frame, key = self.ring.newest(), _letters(e.asked)[:40]
        controls = (await self.controls(frame) if self.controls is not None and frame is not None else None) or []
        for el in controls:
            if key and el.get("role") in FIELD_ROLES and key in _letters(str(el.get("value") or "")):
                return el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
        return None

    async def _exam_wait(self, e: ex.Exam, frame: Frame) -> str | None:
        """Until the chat has finished: its "Final answer" in the window's text,
        no Stop button, and the reply the same for three seconds. Without the
        window's text, the picture, twice the same. 21 December, 13:53: an
        answer was clicked while Gemini was still writing."""
        letter, until, last, same, seen = "", e.waited + CHAT_WAIT_S, None, 0, []
        new_at, busy, stuck = e.waited, False, False
        looks, at_first, sent, e.lost_ask = 0, None, not e.asked, False
        while time.monotonic() < until and not self._stopping():
            await asyncio.sleep(1.5)
            read = await self.page_text() if self.page_text is not None else None
            if read and read[0]:
                reply = ex.chat_reply(read[0], e.asked)
                busy = any(ex.CHAT_BUSY.fullmatch(b) for b in read[1])
                if not sent:
                    looks += 1
                    at_first = at_first if at_first is not None else read[0]
                    in_field = await self._still_in_field(e)
                    key = _letters(e.asked)[:40]
                    sent = not in_field and (busy or read[0] != at_first or any(key in _letters(t) for t in read[0]))
                    if in_field and looks >= 2 and e.returns < 2:
                        e.returns += 1
                        self._log("exam_return_again", number=e.number)
                        self._fresh_step()
                        return f"{self._click(*(e.field or in_field), self.ring.newest() or frame, f'Ask {e.via}')}\npress return"
                    if not sent and looks >= CHAT_SENT_LOOKS:
                        # 22 December: typed into Gemini's new start page, which kept none of it. 47 s went by, three times.
                        stuck = e.lost_ask = True
                        break
                same = same + 1 if reply and reply == last else 0
                if reply != last:
                    new_at = time.monotonic()
                last = reply
                if (
                    not busy
                    and same >= 2
                    and (
                        letter := ex.told(read[0], e.asked) if e.tell else ex.chat_answer(read[0], e.asked, final=True)
                    )
                ):
                    break
                if time.monotonic() - new_at > (CHAT_STILL_BUSY_S if busy else CHAT_STILL_S):
                    stuck = True  # the owner, 21 December: then it is asked again; a restart is often all it needs
                    break
            elif time.monotonic() - e.waited > 15:
                seen.append(
                    await (ex.told_in_picture if e.tell else ex.answer_in_picture)(
                        self.provider, self.ring.newest() or frame
                    )
                )
                if len(seen) >= 2 and seen[-1] and seen[-1] == seen[-2]:
                    letter = seen[-1]
                    break
        if not letter and last and not stuck and not e.tell:
            letter = ex.chat_answer([last], "")  # time is up: whatever it says it chose
        if not letter and e.asks + 1 < CHAT_ASKS and not self._stopping():
            e.asks += 1
            self._log("exam_chat_again", via=e.via, number=e.number, asks=e.asks, stuck=stuck, busy=busy)
            e.stage, e.resend = "read", True
            stop = await self._named(ex.CHAT_BUSY) if busy else None
            return self._click(*stop[:2], frame, stop[2]) if stop else None
        self._log("exam_chat", via=e.via, letter=letter, seconds=round(time.monotonic() - e.waited, 1))
        if not letter and e.lost_ask:
            return self._exam_over(e, f"The question did not get into {e.via}: its field stayed empty. Click into it once, then ask me again.")
        if not letter:
            return self._exam_over(
                e,
                f"{e.via} gave no answer I could read"
                + ("." if e.tell else f" for question {e.number or len(e.done) + 1}."),
            )
        if e.tell:  # into the bubble at the top right
            e.letter, e.stage = letter, "over"
            return f'answer {quote(ex.shown_answer(e))}\ndone "answered"'
        e.letter, e.text, e.why, e.tries, e.stage, e.asks = letter, "", f"{e.via} chose {letter}.", 0, "choose", 0
        return None

    async def _exam_scroll(self, e: ex.Exam, frame: Frame, dy: int) -> str:
        """A scroll in the exam's own window. 21 December, 15:51: the middle of
        the screen was in Gemini's window, and five scrolls moved its chat while
        Submit stayed below the exam's screen."""
        wins = self._windows()
        area = await self._exam_area(e, frame) or (wins[0] if wins else None)
        if area is None:
            return self._scroll(dy)
        x, y, w, h = area
        self._fresh_step()
        self._measured = True
        return f"scroll {round((x + w / 2) * 1000 / frame.width)} {round((y + h / 2) * 1000 / frame.height)} 0 {dy}"

    async def _exam_area(self, e: ex.Exam | None, frame: Frame) -> tuple[int, int, int, int] | None:
        """The exam's part of the screen: the window of the last choice
        clicked, when the chat is not in it too; else the part without the
        chat's field. None when no chat is there or it cannot be told."""
        field = await self._named(_CHAT_FIELD, FIELD_ROLES)
        spot = field[:2] if field else e.field if e is not None and e.via else None
        if e is not None and e.at is not None:
            win = next((r for r in self._windows() if _inside(r, *e.at)), None)
            if win is not None and not (spot and _inside(win, *spot)):
                x, y = max(0, win[0]), max(0, win[1])
                return x, y, min(win[0] + win[2], frame.width) - x, min(win[1] + win[3], frame.height) - y
        if spot:
            return self._question_area(frame, spot)
        return self._side_area(frame) if e is not None and not e.via else None

    async def _exam_find(self, e: ex.Exam, what: str, frame: Frame) -> tuple[int, int] | None:
        """As the 2B sees it, on the exam's part of the screen."""
        look, left, top = await self._exam_look(e, frame)
        spot = await find(self.eyes, what, look)
        if not spot:
            return None
        spot = spot[0] + left, spot[1] + top
        # 23 December: "the circle with the letter A" was found on the window's own buttons, and the click minimized it.
        wins = self._windows()
        if wins and not any(x <= spot[0] < x + w and y + BAR * frame.height <= spot[1] < y + h for x, y, w, h in wins):
            self._log("exam_find_off_page", spot=list(spot))
            return None
        return spot

    async def _exam_look(self, e: ex.Exam, frame: Frame) -> tuple[Frame, int, int]:
        """What a model gets to look at: without the chat, when there is one.
        21 December, 19:46: it named a Submit that was not on the screen, and
        the click for it went into Gemini's window."""
        return _part(frame, await self._exam_area(e, frame))

    async def _question_number(self, frame: Frame, e: ex.Exam | None = None) -> int | None:
        """The number of the open question: from the page's own text when one
        "Question 7" is on the screen outside the list of questions, else as
        the 4B reads it (0: a question without a number; None: no question).
        21 December: a look of the 4B each time, up to four after Next."""
        if (heading := await self._heading_number(frame, e)) is not None:
            self._log("exam_number_read", number=heading)
            return heading
        area = await self._exam_area(e, frame) if e is not None else None
        return await ex.question_number(self.provider, _part(frame, area)[0])

    async def _heading_number(self, frame: Frame, e: ex.Exam | None = None) -> int | None:
        """The one "Question 7" on the screen, from the page's own text."""
        controls = await self._controls_now(frame) or []
        area = await self._exam_area(e, frame) if e is not None else None  # the chat has "Question 3" too
        links = [el for el in controls if el.get("role") in ("AXLink", "AXButton", "AXRow", "AXCell", "AXRadioButton", "AXTab") and _usable(el)]
        sidebar, seen = browser_tabs(controls, area), {}
        for el in controls:
            m = _HEADING.fullmatch(name_of(el)) if el.get("role") in TEXT_ROLES and _usable(el) else None
            if m:
                x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
                if (
                    max(0, sidebar) < x < frame.width
                    and 0 < y < frame.height
                    and _inside(area, x, y)
                    and not any(covers(link, x, y) for link in links)
                ):
                    seen[int(m[1])] = " ".join(name_of(el).split())
        if len(seen) != 1:
            return None
        # A tab called "Question 7", in the sidebar of Zen: the page itself does not say it.
        read = await self.page_text() if self.page_text is not None else None
        if read and read[0] and all(seen[n] not in " ".join(t.split()) for n in seen for t in read[0]):
            return None
        return next(iter(seen))

    async def _question_stem(self, e: ex.Exam, frame: Frame, area=None) -> list[str]:
        """The texts of the question on the screen, without its choices and what else changes on a page."""
        controls = await self._controls_now(frame) or []
        sidebar = browser_tabs(controls, area)
        first = min((y for _, y in (await self._choices_shown(e, frame, area)).values()), default=frame.height)
        out = []
        for el in sorted(controls, key=lambda el: el.get("y") or 0):
            said = " ".join(str(el.get("value") or el.get("title") or "").split())
            if (
                el.get("role") == "AXStaticText" and _usable(el) and el["x"] >= sidebar - 4 and len(said) >= 12 and not ex.STATUS.search(said)
                and not ((m := _CHOICE.match(said)) and not ex.a_sentence(said, m[1]))
                and 0.1 * frame.height < el["y"] + el["h"] // 2 < first and _inside(area, el["x"] + el["w"] // 2, el["y"] + el["h"] // 2)
            ):  # fmt: skip
                out.append(said)
        return out[-3:] if first < frame.height else out  # right above the choices, not a line at the top that changes by itself

    async def _question_there(self, e: ex.Exam, frame: Frame) -> bool | None:
        """Whether the page still has the question that was read; None when it cannot be told. 23 December: without a
        number in its heading, the next question on a white page passed for the same one in the picture, Next was
        pressed again, and a question was skipped."""
        read = await self.page_text() if e.stem and self.page_text is not None else None
        if not read or not read[0]:
            return None
        area = await self._exam_area(e, frame)
        now = await self._question_stem(e, frame, area)
        every = {" ".join(t.split()) for t in read[0]} | {" ".join(name_of(el).split()) for el in await self._controls_now(frame) or []}
        every = {t for t in every if ex.ASK_LINE.strip()[:40] not in t}  # the chat has the question too, as it was asked there
        gone = [t for t in e.stem if not any(x == t or len(t) >= CUT_AT and x.startswith(t) for x in every)]
        if not gone:
            return True
        # Something else is there in its place: not a page that is still loading, or another window's text.
        new = [t for t in read[0] if e.told and t not in e.told and len(t) >= 12 and not ex.STATUS.search(t) and not ex.TAKEN.search(t) and ex.ASK_LINE.strip()[:40] not in t]
        return False if new or any(t not in e.stem for t in now) else None

    async def _note_told(self, e: ex.Exam, frame: Frame) -> None:
        """What the page says before it is sent in, or left."""
        read = await self.page_text() if self.page_text is not None else None
        e.told = {name_of(el) for el in await self._controls_now(frame) or [] if el.get("role") == "AXStaticText"} | {*(read[0] if read else ())}

    async def _submit_shown(self, e: ex.Exam, frame: Frame) -> str:
        """The name of the page's own Submit, when it lists one."""
        area = await self._exam_area(e, frame)
        controls = await self._controls_now(frame) or []
        shown = [name_of(el) for el in controls if el.get("role") not in TEXT_ROLES and _usable(el) and _inside(area, el["x"] + el["w"] // 2, el["y"] + el["h"] // 2)]
        read = await self.page_text() if self.page_text is not None else None
        return next((name for name in (*shown, *(read[1] if read else ())) if ex.SUBMITS.fullmatch(name)), "")  # also below the screen

    async def _exam_went_on(self, e: ex.Exam, frame: Frame) -> int | None:
        """The number of the next question (0: it has none), when that is open; not what the page says about the last one."""
        now = await self._heading_number(frame, e)
        if now and e.number:
            return now if now == e.number + 1 else None
        if await self._question_there(e, frame) is not False:
            return None
        now = await self._question_number(frame, e)
        if now is None or now and e.number:
            return now if now and now == e.number + 1 else None
        area = await self._exam_area(e, frame)
        return now if await self._submit_shown(e, frame) or await self._choices_shown(e, frame, area) else None

    async def _sent_by_controls(self, frame: Frame, e: ex.Exam) -> str | None:
        """What Submit did, from the exam window's own controls: "sent" when
        Submit is gone and the page's Retry is there, or Next in its place, "dialog" when
        something dialog-like is in that window and they are not. None without
        controls, or with Submit still there (a page may keep it after the
        answer went in): then the 4B looks. Right or wrong is left out: the 4B
        said Correct for three answers the page had marked wrong.
        21 December, 17:37: a dialog element of another window of the browser
        (Gemini's) made "What do we do with your submission?" a question."""
        controls = await self._controls_now(frame)
        if not controls:
            return None
        at = e.submit_at or e.at
        win = next(
            (r for r in self._windows() if at and r[0] <= at[0] < r[0] + r[2] and r[1] <= at[1] < r[1] + r[3]), None
        )

        def mine(el) -> bool:
            x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            on = 0 <= x < frame.width and 0 <= y < frame.height
            return on and (win is None or win[0] <= x < win[0] + win[2] and win[1] <= y < win[1] + win[3])

        shown = [el for el in controls if el.get("role") not in FIELD_ROLES and _usable(el) and mine(el)]
        page = [el for el in shown if el.get("layer") != "dialog"]
        if any(ex.SUBMITS.fullmatch(name_of(el)) for el in page):
            # 23 December: the button stays on some pages, the 4B said that nothing was sent, and Submit was pressed on and on.
            said = [name_of(el) for el in page if el.get("role") == "AXStaticText"]
            if e.told and self.page_text is not None and (read := await self.page_text()):
                said += read[0]  # also below the screen
            return "sent" if any(len(t) <= 90 and t not in e.told and ex.TAKEN.search(t) for t in said) else None

        def in_its_place(el) -> bool:  # Boilerexams: Next where Submit was
            return (
                at is not None
                and abs(el["x"] + el["w"] // 2 - at[0]) < 150
                and abs(el["y"] + el["h"] // 2 - at[1]) < 80
            )

        if any(
            ex.AGAIN.fullmatch(name_of(el)) or ex.GOES_ON.fullmatch(name_of(el)) and in_its_place(el) for el in page
        ):
            return "sent"  # the page went on, whatever else is open: not the arrow at the top
        if any(el.get("layer") == "dialog" for el in shown):
            return "dialog"
        return None

    def _windows(self) -> list[list[int]]:
        """The app's windows on the screen, front first, in frame pixels, as
        the last reading of its controls found them."""
        wins = [w for w in (self.app_windows() if self.app_windows is not None else []) if len(w) == 4]
        # 23 December: a notice of Zen's over the page came first, and the questions were looked for in it alone.
        most = max((w * h for _, _, w, h in wins), default=0)
        inside = lambda r, o: o[2] * o[3] > 2 * r[2] * r[3] and r[0] >= o[0] - 4 and r[1] >= o[1] - 4 and r[0] + r[2] <= o[0] + o[2] + 4 and r[1] + r[3] <= o[1] + o[3] + 4  # noqa: E731
        # In a short window that notice is more than an eighth of it: no window of a browser is that low.
        return [r for r in wins if r[2] * r[3] >= 0.12 * most and not (r[3] < 200 and any(inside(r, o) for o in wins))]

    def _behind(self, spot: tuple[int, int]) -> bool:
        """The spot is in a window of the app that is not the front one: a
        click there first brings that window forward."""
        wins = self._windows()
        at = next((i for i, (x, y, w, h) in enumerate(wins) if x <= spot[0] < x + w and y <= spot[1] < y + h), None)
        return bool(at)  # 0: the front window; None: no window known there

    def _question_area(self, frame: Frame, field: tuple[int, int]) -> tuple[int, int, int, int] | None:
        """The exam's part of the screen, to send the chat a picture of it: the
        window without the chat's field, else, in one window, all left of the
        field. None when it cannot be told."""
        wins = self._windows()
        inside = [r for r in wins if not (r[0] <= field[0] < r[0] + r[2] and r[1] <= field[1] < r[1] + r[3])]
        if inside:
            # What the user sees most of. 22 December: a wider window behind the exam's was taken for it, and
            # the screenshots had a strip of Gemini in them.
            x, y, w, h = max(inside, key=lambda r: _shown(wins, r))
        elif len(wins) > 1 and (behind := next((r for r in wins[1:] if wins[0][0] - r[0] >= 200), None)):
            # The chat's window lies over a wide one with the exam: what is left of it.
            x, y, w, h = behind[0], behind[1], wins[0][0] - behind[0], behind[3]
        elif field[0] > frame.width // 3:
            chat = next((r for r in wins if r[0] <= field[0] < r[0] + r[2]), [0, 0, frame.width, frame.height])
            x, y, w, h = chat[0], chat[1], field[0] - chat[0] - 40, chat[3]
        else:
            return None
        x, y = max(0, x), max(0, y)
        w, h = min(w, frame.width - x), min(h, frame.height - y)
        return (x, y, w, h) if w >= 200 and h >= 150 else None

    async def _no_submit_shown(self, frame: Frame, area=None) -> bool:
        """The app lists the page's controls, and no Submit button is on the
        screen (the app leaves out what starts below it): the question and its
        choices may go on below. False when the app lists no controls: then
        the solver says MORE, or not."""
        controls = await self._controls_now(frame) or []
        buttons = [
            el for el in controls
            if el.get("role") not in FIELD_ROLES and _usable(el) and _inside(area, el["x"] + el["w"] // 2, el["y"])
        ]  # fmt: skip
        return len(buttons) >= 3 and not any(
            ex.SUBMITS.fullmatch(name_of(el)) and el["y"] < frame.height for el in buttons
        )

    async def _goes_on_below(self, e: ex.Exam | None, frame: Frame, area=None) -> bool:
        """The question has choices below the screen. A missing Submit alone
        does not say so: 21 December, 22:01, all six were on the screen, only
        Submit was not, and the page was scrolled before it was solved."""
        if not await self._no_submit_shown(frame, area):
            return False
        shown = await self._choices_shown(e, frame, area)
        ys = [y for _, (_, y) in sorted(shown.items())]
        if len(ys) < 2 or ys != sorted(ys):
            # The app does not list the choices. A Submit that the 4B sees ends the question all the same.
            return await self._button(frame, ex.SUBMITS, SUBMIT_DOES, ex.ENDS_ALL, strict=True, within=area) is None
        apart = sorted(b - a for a, b in zip(ys, ys[1:], strict=False))[(len(ys) - 1) // 2]
        floor = self._seen(frame, area)[1]
        if ys[-1] + (0.5 if apart > 150 else 0.3) * apart > floor:
            return True  # the last one is cut off; a graph has to be there whole
        read = await self.page_text() if self.page_text is not None else None
        last = max((ex.last_choice(texts, _CHOICE) for texts in read), default="") if read else ""
        if last >= max(shown):  # the page's own text, also what is below the screen
            return last > max(shown)
        return ys[-1] + apart >= floor  # with room for one more, and none there, it was the last

    async def _more_choices(self, shown: dict, frame: Frame) -> bool:
        """The page's own text names a choice after the last one on the screen. 23 December: without submitting, the
        rest of a long question was not looked at, and the best of the choices on the screen was taken."""
        if self.page_text is None or not (read := await self.page_text()):
            return False
        if len(shown) < 2:  # "a. Oxygen", "1. Oxygen": the first are on the screen, and the last is not
            names = {" ".join(name_of(el).split()) for el in await self._controls_now(frame) or [] if _usable(el) and el["y"] + el["h"] // 2 < 0.98 * frame.height}
            return any((row := ex.small_row(texts)) and {*row[:2]} <= names and row[-1] not in names for texts in read)
        return max((ex.last_choice(texts, _CHOICE) for texts in read), default="") > max(shown)

    async def _choice_control(self, e: ex.Exam, frame: Frame) -> tuple[int, int] | None:
        """The choice with that letter on the question page."""
        return (await self._choices_shown(e, frame)).get(e.letter)

    async def _choices_shown(self, e: ex.Exam | None, frame: Frame, area=None) -> dict[str, tuple[int, int]]:
        """The choices on the screen by their letters, from the page's own
        controls: the topmost one named so, not in the chat's window."""
        controls = await self._controls_now(frame) or []
        via = e is not None and e.via
        area = area or (await self._exam_area(e, frame) if e is not None else None)
        field = await self._named(_CHAT_FIELD, FIELD_ROLES) if via and area is None else None
        top = max(
            0.13 * frame.height, area[1] + 0.085 * frame.height if area is not None else 0
        )  # above it is the browser's bar
        found: dict[str, tuple[int, int]] = {}
        rects: dict[str, tuple[int, int, int, int]] = {}
        named: list[tuple[str, int, int, int, int]] = []
        sidebar = browser_tabs(controls, area)  # a tab called "A recipe" is no choice A
        for el in controls:
            m = _CHOICE.match(name_of(el)) if el.get("x", 0) >= sidebar - 4 else None
            if not m or el.get("role") in FIELD_ROLES or not _usable(el) or ex.a_sentence(name_of(el), m[1]):
                continue  # a sentence: the question itself, "A 10-foot ladder is leaning ..."
            x, y = el["x"] + min(el["w"] // 2, 40), el["y"] + el["h"] // 2
            if not _inside(area, x, y) or field and abs(x - field[0]) < 300:
                continue  # in the chat's window: its answer says "C" too
            if 0 < x < frame.width and top <= y < frame.height:
                named.append((m[1], el["x"], el["y"], el["w"], el["h"]))
                if m[1] not in found or (y, x) < found[m[1]][::-1]:
                    found[m[1]], rects[m[1]] = (x, y), named[-1][1:]
        # The letter in its circle, not the middle of what the screen shows of its box: with half of
        # B's graph below the screen, that was 30 px above the circle (21 December, 21:41).
        for letter, box in rects.items():
            inner = [
                r
                for name, *r in named
                if name == letter
                and tuple(r) != box
                and r[2] <= 80
                and r[3] <= 80
                and _inside(box, r[0] + r[2] // 2, r[1] + r[3] // 2)
            ]
            if inner:
                x, y, w, h = min(inner, key=lambda r: r[0])
                found[letter] = x + w // 2, y + h // 2
        return found

    async def _exam_marked(self, e: ex.Exam, frame: Frame, clicked) -> str:
        """The letter of the choice that is selected: by the colour of its
        circle; the 4B's word only on a page whose circles tell nothing."""
        spots = await self._choices_shown(e, frame)
        if clicked is not None and e.letter not in spots:
            spots[e.letter] = clicked[1:]
        on = [letter for letter, spot in spots.items() if ex.filled(frame, spot)]
        if len(on) == 1:
            e.fills = True
            return on[0]
        if e.fills and not on:
            return ""
        return await ex.picked(self.provider, (await self._exam_look(e, frame))[0])

    async def _exam_choose(self, e: ex.Exam, frame: Frame) -> str | None:
        """The choice, then a look at whether it is the one that is marked."""
        clicked, e.clicked = e.clicked, None
        if e.seen is not None:  # after a scroll: not a click by the picture from before it
            area = await self._exam_area(e, frame)
            seen, e.seen = e.seen, None
            frame = await self._new_frame(seen, 1.5, lambda a, b: not ex.moved(a, b, area))
        if clicked is not None:
            before, x, y = clicked
            area = await self._exam_area(e, frame)
            sides = (max(area[0], x - 60), area[0] + area[2]) if area is not None and _inside(area, x, y) else None
            frame = await self._new_frame(before, 1.5, lambda a, b: not ex.changed_near(a, b, y, sides=sides))
            if e.tries < 2 and not ex.changed_near(before, frame, y, sides=sides) and not ex.filled(frame, (x, y)):
                # 21 December: the question text was clicked, and the 4B said A was selected.
                # Once only: a choice that was selected already does not change either.
                self._log("exam_click_no_change", want=e.letter)
                marked = ""
            else:
                marked = await self._exam_marked(e, frame, clicked)
        else:
            marked = await self._exam_marked(e, frame, None) if e.tries else ""
        if e.tries and marked == e.letter:
            e.tries, e.stage = 0, "submit" if e.submits else "next"
            if not e.submits:
                e.done.append((e.number, e.letter, e.text, "", e.why))
            return None
        if e.tries:
            self._log("exam_marked", want=e.letter, marked=marked)
        if e.tries >= 4:
            return self._exam_over(
                e, f"For question {e.number or len(e.done) + 1} the answer is {e.letter}, but I could not select it."
            )
        if e.tries == 2:  # it may be above or below what the screen shows
            e.tries += 1
            dy, e.scrolled = (-e.scrolled, 0) if e.scrolled else (self._stride(READ_SCROLL), self._stride(READ_SCROLL))
            e.seen = frame
            return await self._exam_scroll(e, frame, dy)
        shown = await self._choices_shown(e, frame) if e.tries != 1 else {}
        spot = shown.get(e.letter)
        row = min(shown, default="")  # "ABC" of A, B, C and a line "I. does not exist"
        while row and chr(ord(row[-1]) + 1) in shown:
            row += chr(ord(row[-1]) + 1)
        if spot is None and len(row) > 1 and e.hunts < EXAM_SCREENS:
            # Other choices are on the screen, this one is further down (or up): nothing to click yet.
            e.hunts += 1
            dy = self._stride(HUNT_SCROLL) if e.letter > row[-1] else -self._stride(HUNT_SCROLL)
            e.scrolled = max(0, e.scrolled + dy)
            e.seen = frame
            self._log("exam_choice_off_screen", want=e.letter, shown=row)
            return await self._exam_scroll(e, frame, dy)
        if spot is not None and e.hunts < EXAM_SCREENS and spot[1] > self._seen(frame, await self._exam_area(e, frame))[1] - 0.08 * frame.height:
            # Half below the screen: whether it is selected could not be seen after the click. Once.
            e.hunts = EXAM_SCREENS
            e.scrolled += self._stride(HUNT_SCROLL)
            e.seen = frame
            return await self._exam_scroll(e, frame, self._stride(HUNT_SCROLL))
        if spot is None:
            names = [
                f'the answer choice {e.letter}: "{e.text}"' if e.text else f"the answer choice {e.letter}",
                f"the circle with the letter {e.letter}",
            ]
            spot = await self._exam_find(e, names[e.tries % 2], frame)
        e.tries += 1
        if spot is None:
            return None
        if shown:  # the question itself, when only the text over it was on the screen that was read first
            e.stem = list(dict.fromkeys([*e.stem, *await self._question_stem(e, frame, await self._exam_area(e, frame))]))
        e.clicked, e.at = (frame, spot[0], spot[1]), spot
        click = self._click(*spot, frame, f"choice {e.letter}")
        if e.tries == 1 and self._behind(spot):
            # The owner, 21 December: the chat's window is in front after the question went
            # into it; the first click on the exam's window only brings it forward.
            self._log("exam_window_forward", letter=e.letter)
            return f"{click}\nwait 700\n{click}"
        return click

    async def _exam_submit(self, e: ex.Exam, frame: Frame) -> str | None:
        """Submit, however far below: a scroll at a time, until it is there or
        the page moves no further. The owner, 21 December: it gave up on it
        after one scroll, on a page of three screens."""
        area = await self._exam_area(e, frame)
        if e.seen is not None:
            frame = await self._new_frame(e.seen, 1.5, lambda a, b: not ex.moved(a, b, area))
        hit = await self._button(
            frame,
            ex.SUBMITS,
            SUBMIT_DOES,
            ex.ENDS_ALL,
            strict=True,
            within=area,
        )
        if hit is None:
            ended = e.seen is not None and not ex.moved(e.seen, frame, area)
            if ended or e.tries >= EXAM_SCREENS:
                return self._exam_over(e, "I selected the answer, but found no button to submit it.")
            e.tries += 1
            e.scrolled += self._stride(READ_SCROLL)
            e.seen = frame
            return await self._exam_scroll(e, frame, self._stride(READ_SCROLL))
        e.tries, e.stage, e.before, e.submit_at, e.seen = 0, "sent", frame, hit[:2], None
        e.sends += 1
        await self._note_told(e, frame)
        return self._click(*hit[:2], frame, hit[2])

    def _exam_on_its_own(self, e: ex.Exam, now: int) -> str | None:
        """23 December: after Submit the page goes on by itself. Its Next would leave the new question out, its Submit send it in empty."""
        self._log("exam_sent", number=e.number, went="on")
        e.done.append((e.number, e.letter, e.text, "", e.why))
        if len(e.done) >= e.count:
            return self._exam_over(e)
        e.next_question(now or None)
        return None

    async def _exam_sent(self, e: ex.Exam, frame: Frame) -> str | None:
        """What Submit did. It is pressed once: where it was, Next may be now."""
        if e.before is not None:
            frame = await self._new_frame(e.before, 3.0, self._same_picture)
        if e.sends and (now := await self._exam_went_on(e, frame)) is not None:
            return self._exam_on_its_own(e, now)
        went = await self._sent_by_controls(frame, e)
        if went is None:
            went = await ex.after_submit(self.provider, (await self._exam_look(e, frame))[0])
        self._log("exam_sent", number=e.number, went=went)
        for _ in range(3 if went == "open" and e.tries == 0 else 0):
            if went != "open" or self._stopping():
                break
            # It may still be sending. 23 December: pressed again too early, it is Next that is there by then.
            await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5)
            frame = self.ring.newest() or frame
            if (now := await self._exam_went_on(e, frame)) is not None:
                return self._exam_on_its_own(e, now)
            went = await self._sent_by_controls(frame, e) or await ex.after_submit(
                self.provider, (await self._exam_look(e, frame))[0]
            )
        if went == "dialog" and await self._sent_by_controls(frame, e) == "sent":
            went = "sent"  # the page's own Next or Retry is there: no window in front of it
            self._log("exam_no_dialog", went=went)
        if (
            went == "dialog"
            and (controls := await self._controls_now(frame))
            and not any(el.get("layer") == "dialog" for el in controls)
        ):
            # 20 December, Boilerexams: the link "What do we do with your submission?" under Scratchpad,
            # Retry and Next passed for a question to the user. No window is open: with Next there, it was sent.
            went = "sent" if any(ex.GOES_ON.fullmatch(name_of(el)) and _usable(el) for el in controls) else "open"
            self._log("exam_no_dialog", went=went)
        if went == "dialog":
            asks, buttons = await ex.what_it_asks(self.provider, (await self._exam_look(e, frame))[0])
            e.stage = "asked"
            self.exam_left = e
            choices = f" ({buttons})" if buttons else ""
            return f"say {quote(f'The page asks you something: {asks or chr(34)}{choices}. That is yours to choose. Pick one, then say: go on.')}"
        if went == "open":
            if e.sends < 3:
                e.stage = "submit"
                return None
            return self._exam_over(e, "I pressed Submit, but the page did not take the answer.")
        e.tries = 0
        e.done.append((e.number, e.letter, e.text, went, e.why))
        e.stage = "next"
        return None

    async def _exam_next(self, e: ex.Exam, frame: Frame) -> str | None:
        if len(e.done) >= e.count:
            return self._exam_over(e)
        if e.sends and (now := await self._exam_went_on(e, frame)) is not None:
            e.next_question(now or None)  # it went on by itself after all
            return None
        area = await self._exam_area(e, frame)
        ended = False
        if e.seen is not None:
            seen, e.seen = e.seen, None
            frame = await self._new_frame(seen, 1.5, lambda a, b: not ex.moved(a, b, area))
            ended = not ex.moved(seen, frame, area)
        hit = await self._question_link(frame, e.number + 1, area) if e.number else None
        hit = hit or await self._button(
            frame, ex.GOES_ON, "goes on to the next question", ex.ENDS_ALL, strict=not e.ways, within=area
        )
        if hit is None and e.ways < EXAM_SCREENS and not (ended and e.ways > 1):
            # Boilerexams without submitting: the arrow at the top of the page, off the screen when the
            # choice was further down (21 December, 21:41). Up to it, else down to the end of the page.
            e.ways, e.seen = e.ways + 1, frame
            return await self._exam_scroll(e, frame, -9000 if e.ways == 1 else self._stride(READ_SCROLL))
        if hit is None and not e.submits and ex.says_no_submit(self.task) and (stuck := await self._submit_shown(e, frame)):
            return self._exam_over(e, f"The page goes on only after {quote(stuck)}, and you said not to submit.")
        if hit is None:
            return self._exam_over(e, "That was the last question, or I found no way to the next one.")
        e.stage, e.before, e.address = "moved", frame, await self._read_page()
        await self._note_told(e, frame)
        return self._click(*hit[:2], frame, hit[2])

    async def _no_way_back(self, e: ex.Exam) -> str:
        """Why "back" would not lead to a question: the page says that the exam is over, or its address is still the
        same, so that "back" leaves the exam (and closes the tab in Zen, when nothing was open in it before)."""
        read = await self.page_text() if self.page_text is not None else None
        if read and any(len(t) <= 200 and ex.FINISHED.search(t) for t in read[0]) and not any(ex.SUBMITS.fullmatch(b) for b in read[1]):
            return "That was the last question."
        return "That was the last question, or the page did not go on." if e.address and e.address == await self._read_page() else ""

    async def _question_link(self, frame: Frame, number: int, area=None) -> tuple[int, int, str] | None:
        """ "Question 4" in a list beside the page: exactly that one."""
        controls = await self._controls_now(frame) or []
        for el in controls:
            m = ex.A_QUESTION.match(name_of(el))
            if m and int(m[1]) == number and el.get("role") in ("AXLink", "AXButton") and _usable(el):
                x, y = el["x"] + min(el["w"] // 3, 80), el["y"] + min(el["h"] // 2, 20)
                if (
                    0 < x < frame.width
                    and 0 < y < 0.97 * frame.height
                    and _inside(area, x, y)
                    and not covered(el, x, y, controls, frame.height)
                ):
                    return x, y, f"Question {number}"
        return None

    async def _exam_moved(self, e: ex.Exam, frame: Frame) -> str | None:
        """Exactly one question on, or back to where that is."""
        frame = await self._new_frame(e.before, 4.0, self._same_picture)
        now = await self._question_number(frame, e)
        same = await self._question_there(e, frame)
        for i in range(3 if e.number else 5):  # without a number, a question left out would not be noticed: more patience
            if now is not None and not (e.number and now == e.number) and not (not now and same) or self._stopping():
                break
            # Still loading, most likely.
            if not await self.ring.wait_for(lambda g, seq=frame.seq: g.seq > seq, 1.5) and now is not None and i >= (1 if e.number else 3):
                break
            frame = self.ring.newest() or frame
            now = await self._question_number(frame, e)
            same = await self._question_there(e, frame)
        want = e.number + 1 if e.number else None
        self._log("exam_moved", was=e.number, now=now)
        if now is None and e.scrolled:
            # Submit was further down, and the next question may open there: its heading is above.
            dy, e.scrolled = -(e.scrolled + self._stride(READ_SCROLL)), 0
            return await self._exam_scroll(e, frame, dy)
        if now is None or now and want and now > want:
            # The front page, or a question left out: back once.
            e.lost += 1
            if e.lost > 2:
                self.exam_left = e
                return self._exam_over(
                    e,
                    f"I lost the page after question {e.number or len(e.done)}. Open the next question and say: go on.",
                )
            e.before = frame
            if want and (hit := await self._question_link(frame, want, await self._exam_area(e, frame))):
                return self._click(*hit[:2], frame, hit[2])
            if why := await self._no_way_back(e):
                return self._exam_over(e, why)
            self._fresh_step()
            return "press cmd+["
        if now and e.number and now < e.number:
            return self._exam_over(e, "That was the last question.")  # it begins again
        if now and now == e.number or not now and (self._same_picture(e.before, frame) if same is None else same):
            e.tries += 1
            if e.tries > 2:
                return self._exam_over(e, "That was the last question, or the page did not go on.")
            e.stage = "next"
            return None
        e.next_question(now or None)
        return None
