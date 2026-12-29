"""Questions on a page, one after the other: "solve every problem, press
submit, and go to the next one".

Left to plan this, a 4B submitted twice where Next had taken the place of
Submit, skipped question 2 that way, and went to the front page (19 December).
So code goes through the questions, and the models only answer small things:
the solver which choice is right, the planner what is on the screen now.
"""

from __future__ import annotations

import asyncio
import collections
import math
import re
from contextlib import suppress
from dataclasses import dataclass, field, replace
from io import BytesIO

from PIL import Image, ImageChops, ImageFilter

from ..types import Frame, Message
from .look import _ask

_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_Q = r"(?:problems?|questions?|exercises?|ones?|pages?)"
_SOLVES = r"\b(?:solv\w*|do|doing|answer\w*|complete|finish|(?:work|figure) (?:through|on|out)|go(?:ing)? through)\b"
_ALL = re.compile(
    rf"\b(?:every|each|all)\b(?:\s+(?:of|the|these|those|single|my|other|remaining)){{0,4}}(?:\s+(?!{_Q}\b|in\b|for\b|about\b|on\b|from\b|and\b|my\b|files?\b)[\w'-]+){{0,2}}\s+{_Q}\b|\bthe (?:whole|entire|rest of the) (?:exam|quiz|test|homework|set)\b"
    r"|\b(?:until|till) (?:you(?:'re| are)|it(?:'s| is)|they(?:'re| are)|the (?:exam|quiz|test) is) (?:all )?(?:done|finished|complete|over|through)\b|\bgo through (?:this|the|my) (?:\w+ )?(?:exam|quiz|test)\b"
    # 21 December, 12:13 and 12:15: "keep going until you complete the exam" did 2, "don't stop. Just loop it." did 1.
    r"|\b(?:until|till|to) (?:you |we |it )?(?:complete|finish|end|get through|reach the end of|are done with|'re done with) (?:the |this |my |all (?:the )?)?(?:exam|quiz|test|set|homework|assignment|worksheet|questions|problems)\b"
    r"|\b(?:keep (?:going|doing|solving|answering|on going)|don'?t stop|do not stop|never stop|without stopping|non-?stop|loop (?:it|this|that|them|through)|on (?:a )?loop|in a loop"
    r"|(?:the|this|my) (?:whole|entire) (?:\w+ ){0,2}?(?:practice|assignment|worksheet|ixl|lab|thing)"
    r"|continue (?:until|till|to the end|on to the end)|(?:to|until|till) the (?:end|last (?:one|question|problem)))\b",
    re.I,
)
_SOME = re.compile(
    rf"\b(?:the )?(?:(?:next|first|following|these|those)\s+)?(\d+|{'|'.join(_NUMBERS)})\s+(?:more |of (?:the|these) )?(?:(?!of\b|and\b|times\b|minutes?\b|to\b|in\b|on\b)[a-z]+ ){{0,2}}?{_Q}\b",
    re.I,
)
_NEXT = re.compile(
    rf"\b(?:then|and|after)\b.{{0,60}}\b(?:next|following|second|2nd|other)\s+(?:{_Q}|1)\b|\bthe next (?:one|problem|question) too\b|(?:submit|check)\W+(?:and |then )?next\W*$|\b(?:and|then)\s+(?:then )?(?:move|go|skip|slide) (?:on |right |over )*(?:in)?to the next(?: one)?\b",
    re.I,
)
_SUBMIT = re.compile(r"\b(?:submit\w*|turn (?:it|them) in|check (?:it|them|(?:the|my|your|every|each|all)(?: (?:of )?(?:the|my))? answers?|if|each one|every one|everything|(?:the |your |my )?answers?(?=\s*(?:$|[.,!;]|please|when|after|at the end))|when (?:you're |you are |it's )?(?:done|finished))|(?:click|hit|press|tap|and|then|,)\s*(?:on )?(?:the )?check(?: (?:button|on everything|for each one|after each|each time))?(?=\s*(?:$|[.,!?;]|and\b|after\b|for\b|on\b|button\b|when\b|every\b|each\b)))\b", re.I)
# "No submitting", "I'll submit it myself", "leave the submit button alone" (22 December: "no submitting" was read as submit).
_SENT_IN = r"(?:submit\w*|turn\w* (?:it|them|this|that|anything) in|hand\w* (?:it|them|this|that|anything) in|check(?:ing)? (?:it|the answer|my answer|your answer)|send\w* (?:it|them|anything) in|(?:the )?submit(?: button)?|(?:hit|click|press|tap)\w* (?:on )?(?:the )?check(?: answers?)?(?: button)?)"
_NOT_SENT = re.compile(
    rf"\b(?:do not|don'?t|dont|without|never|no|not|avoid|skip|leave|stay away from|ignore|stop (?:before|short of)|before|instead of|rather than|except|hold off on|no need to|won'?t|isn'?t|nothing)\b"
    rf"(?:(?!\b(?:but|then|until|unless|forget|just|and)\b)[^.;!?]){{0,40}}?\b{_SENT_IN}|\bi(?:'ll| will|'m going to| want to| can)? (?:do the |handle the |take care of )?{_SENT_IN}|\b{_SENT_IN}\s+(?:\w+\s+){{0,3}}?(?:myself|alone|later|yet)\b|\bnothing (?:gets|is) submitted\b"
    rf"|\b(?:tell(?:ing)? me|let(?:ting)? me know|show me|ask me|remind me)\s+(?:when|before|if|how|where)\b[^.;!?]{{0,30}}?\b{_SENT_IN}|\b{_SENT_IN}\s+(?:when|once|after|until|unless) i (?:say|tell|check|look|have)\b|\bwait\b[^.;!?]{{0,20}}\bbefore\b[^.;!?]{{0,20}}\b{_SENT_IN}",
    re.I,
)
# 23 December: "let me submit", "refrain from submitting", "you shouldn't submit", "submit nothing" were read as a yes.
_THEIRS = re.compile(
    rf"\blet me (?:be the one to |do the |handle the |take care of (?:the )?)?(?:\w+ )??{_SENT_IN}|\bi(?:'d| would) (?:rather|like to|prefer to|want to) (?:\w+ )??{_SENT_IN}|\bi(?:'m| am) (?:the one )?(?:who (?:will |is going to )?|to )?{_SENT_IN}"
    rf"|\b(?:refrain from|resist|(?:should|must|can|could|may|need)(?:n'?t| not)|cannot|aren'?t (?:to|allowed to)|are not (?:to|allowed to)|not allowed to|forbidden to)\b[^.;!?]{{0,20}}?\b{_SENT_IN}"
    rf"|\b{_SENT_IN}\s+(?:nothing|none|no (?:answers?|questions?)|is (?:my|up to me|for me|mine|on me|off))\b|\b(?:submission|submitting|submit button) is (?:my|up to|mine|off|for me)\b",
    re.I,
)
_FORGET = re.compile(r"\b(?:do not|don'?t|dont|never) (?:forget|stop|skip|quit|be afraid)\b(?:(?!\b(?:do not|don'?t|dont|never|without)\b)[^.;!?]){0,60}", re.I)


def _typed(task: str) -> str:
    """With the usual apostrophe, and "them" for "'em"."""
    return re.sub(r"(?<=\s)'?em\b", "them", task.replace("\u2019", "'"), flags=re.I)


def says_no_submit(task: str) -> bool:
    said = _FORGET.sub("", _typed(task))
    return _NOT_SENT.search(said) is not None or _THEIRS.search(said) is not None


def submits_too(task: str) -> bool:
    """Whether the answers are to be sent in. Said both ways, they are not: that can be done later, and not undone."""
    said = _FORGET.sub(lambda m: re.sub(r"\b(?:do not|don'?t|dont|never)\b", "", m[0], flags=re.I), _typed(task))
    return bool(_SUBMIT.search(said)) and not _NOT_SENT.search(said) and not _THEIRS.search(said)


_PICKS = re.compile(r"\b(?:click|select|choose|pick|press|tap|mark|enter|put)\b", re.I)


# 20 December: "Look at the problem, turn it into text, and put it into Gemini on the right side.
# Then select the answer Gemini gives on the left." The 4B typed it into the exam page, twice.
CHATS = {
    "gemini": "Gemini",
    "chatgpt": "ChatGPT",
    "chat gpt": "ChatGPT",
    "claude": "Claude",
    "copilot": "Copilot",
    "perplexity": "Perplexity",
    "grok": "Grok",
    "deepseek": "DeepSeek",
}
# 21 December, 16:09: "put it into the AI chatbot I have on the right of my screen" named none.
# Without its field on the screen, the solver works the question out after all.
SOME_CHAT = "AI chat"
CHATS |= dict.fromkeys(
    ["gemin", "gemeni", "geminy"], "Gemini"
)  # 21 December, 22:01: "using Gemin on the right" was solved without it
CHATS |= dict.fromkeys(
    ["ai chatbot", "ai chat bot", "ai chat", "chatbot", "chat bot", "ai assistant", "chat window", "chat", "ai"],
    SOME_CHAT,
)
_CHAT_NAMES = "|".join(sorted(CHATS, key=len, reverse=True))
_RELAY = re.compile(
    # "put it into Gemini", "paste the question in ChatGPT"
    r"\b(?:put|paste|type|copy|send|give|enter|ask|feed|plug)\b.{0,80}?\b(?:in|into|to|on|in to|onto|with)\s+(?:the\s+)?(?P<chat>"
    + _CHAT_NAMES
    + r")\b"
    # "ask Gemini", "ask a Gemini" (22:21, as speech heard it), "use Gemini", "check with Gemini", "have Gemini solve it"
    r"|\b(?:ask|asking|use|using|via|through|check with|have|let|get .{0,30}?\bfrom|from|according to|get(?=\s+\w+(?:\s\w+)?\s+to\b)|(?:with )?(?:the )?help (?:of|from))\s+(?:a\s+|an\s+|the\s+)?(?P<asked>"
    + _CHAT_NAMES
    + r")\b"
    # "solve question 5 with Gemini"
    r"|\b(?:solve|do|answer|finish|complete|work out)\b.{0,60}?\bwith\s+(?P<using>"
    + "|".join(k for k, v in CHATS.items() if v != SOME_CHAT)
    + r")\b"
    # "give Gemini the question", "show Gemini", "tell Gemini" (21 December, 15:51: solved without it)
    r"|\b(?:give|send|show|tell|pass|hand|paste|type)\s+(?:it\s+|them\s+)?(?:to\s+)?(?:a\s+|the\s+)?(?P<given>"
    + _CHAT_NAMES
    + r")\b"
    # "Look at ChatGPT and solve this", "find the answer in ChatGPT", "Gemini, answer this question"
    r"|\b(?:look at|go (?:in)?to|into|open(?: up)?|switch to|(?:find|get|look up|work out|answer|solve|do)\b.{0,60}?\b(?:in|on|with))\s+(?:the\s+)?(?P<found>"
    + "|".join(k for k, v in CHATS.items() if v != SOME_CHAT)
    + r")\b|(?:^|,)\W*(?:(?:hey|ok|okay|yo|please)\W+)?(?P<called>"
    + "|".join(k for k, v in CHATS.items() if v != SOME_CHAT)
    + r")(?=\s*(?:,|\.\.\.|on (?:the |my )?(?:right|left)|on the|to the)|\s+(?:right|left)\b)"
    # "Gemini's answer", "what Gemini says", "the answer Gemini gives"
    r"|\b(?P<says>"
    + _CHAT_NAMES
    + r")(?:'s\s+answer|\s+(?:says|said|gives|gave|thinks|picks|chooses|answers|for (?:an?|the) answer))\b",
    re.I | re.S,
)


_UMS = re.compile(r"(?:(?<=^)|(?<=[\s,]))(?:u+h+|u+m+|ugh|yo|like(?=,)|you know(?=,)|(?<=,)\s*like)[\s,.]+|,\s*(?:like|you know|u+h+|u+m+)(?=,)|(?<=\band )like (?=(?:submit|click|pick|select|press|hit|do|solve|go|check)\b)", re.I)
_SLANG = re.compile(
    r"(?P<a>\b(?:please |just |can you |you |and |to |then |go )*)\b(?:knock(?:ing)? (?:out|off)|smash|crush|blast through|power through|breeze through|get through|grind (?:out|through)|run through|take care of|handle|tackle|bang out|nail|ace|help me (?:to )?(?:finish|solve|answer|do|with)|help with) "
    r"(?=(?:all|every|each|this|these|those|the|my|\d|two|three|four|five|six|seven|eight|nine|ten|next|(?:\w+ ){0,4}(?:questions?|problems?|exercises?|homework|quiz|test|exam|worksheet|assignment)\b))",
    re.I,
)
# "Just tell me the answer, don't click anything"
_NO_CLICKS = re.compile(
    r"\bno (?:clicks?|clicking|touching|selecting|pressing)\b(?:,? (?:no|or) (?:clicks?|submit\w*|clicking|nothing|touching|selecting|pressing)\b)*|\b(?:do not|don'?t|dont|without|no need to|never|not)\b[\s,]+(?:(?:\w+|like)[\s,]+){0,2}?(?:click|select|pick|press|touch|mark|tap|type|do)\w*(?:\s+(?:on\s+)?(?:anything(?! else)|nothing(?! else)|any(?: of (?:it|them|the \w+))?|stuff|a thing|it|them|the \w+))?(?:[\s,]+(?:or|and|nor)[\s,]+(?:\w+[\s,]+){0,2}?(?:click|submit|select|press|type)\w*(?: (?:it|anything|them))?)*",
    re.I,
)
_TELLS = re.compile(r"\b(?:tell me|give me|say|read (?:me |it |the answer)|let me know|what(?:'s| is)|show me|explain|answer|peep)\b", re.I)


# "I'll click it myself", "let me pick it"
_CLICKS_THEMSELVES = re.compile(r"\b(?:i(?:'ll| will|'m going to| am going to| want to|'d like to)|let me) (?:then )?(?:click|select|pick|choose|press|mark|tap)(?: on)? (?:it|that|them|the answers?|the (?:right )?(?:one|choice)|one)(?: in)?(?: myself| on my own| after(?:wards)?)?(?=\W*(?:$|[,.;!]|and\b|but\b))", re.I)


# "Don't select anything until you've answered them all", "don't click anything except the answers"
_ONLY_UNTIL = re.compile(r"\W*(?:until|till|unless|before|except|but the|other than|besides|wrong|twice)\b", re.I)


def _touches_nothing(task: str) -> bool:
    """ "Don't click anything", "no clicking": not "don't click submit", not "anything else", not "anything until ..."."""
    return any(
        (re.match(r"\W*no\b", m[0], re.I) or re.search(r"\b(?:anything|nothing)\b", m[0], re.I))
        and not _ONLY_UNTIL.match(task[m.end() :])
        for m in _NO_CLICKS.finditer(task)
    )


def only_tells(task: str) -> bool:
    """ "Tell me the answer, but don't click anything"."""
    task = task.replace("\u2019", "'")
    m = _NO_CLICKS.search(task)
    if m is not None and re.search(r"\b(?:click|press|hit|tap|touch) (?:on )?(?:the )?(?:submit|check)(?: button)?\W*$", m[0], re.I) and not re.search(r"\b(?:anything|nothing)\b", m[0], re.I) or m is not None and re.match(r"\s*(?:on )?(?:the )?(?:submit|check)\b", task[m.end() :], re.I):
        return False  # "answer all the questions, but do not click submit"
    if m is not None and _ONLY_UNTIL.match(task[m.end() :]):
        return False
    return m is not None and not submits_too(task) and re.match(r"\s*(?:(?:anything|nothing|any(?:thing)? of (?:it|them))\s+)?else\b", task[m.end() :], re.I) is None and re.search(r"anything|nothing|clic?k|\b(?:select|pick|press|touch|tap|mark) (?:it|them|that|one|any)\b", m[0], re.I) is not None and (_TELLS.search(task) is not None or re.search(_SOLVES, task, re.I) is not None) and not _PICKS_ANSWER.search(_NO_CLICKS.sub(" ", task))


# What a set of questions is called. "Lab" and "final" only where no other word follows ("the final version").
_SET = (
    r"(?:quiz(?:zes)?|test|exam|midterm|homework|hw|assignment|worksheet|(?:problem|question|practice) set|pset|practice|assessment|checkpoint|module|activity|study plan|knowledge check|check-?in|exit ticket|warm-?up|do now"
    r"|(?:unit|chapter|test|exam|final|section|topic) review|ixl|my ?(?:math )?lab|(?:lab|final|finals)(?=\W*(?:$|[,.;!]|(?:and|but|then|for me|on|from|without|until|till|is|gets?|to the end|i'll|submit\w*|no|please|now|done|finished)\b)))"
)
_SET_OF = rf"(?:this|the|my|that|our)\s+(?:(?:whole|entire|rest of (?:this|the|my))\s+)?(?P<%s>(?:[\w'-]+\s+){{0,3}}?{_SET})"
_UNTIL_DONE = re.compile(
    rf"\b(?:(?:just |please )*(?:keep (?:going|working|at it|doing \w+|on)|go(?: on)?|continue|work|don'?t stop|do not stop|never stop|run|stay on it)[\s,]+)?(?:until|till|'til)\s+{_SET_OF % 'a'}\s+(?:is|are|gets|shows as|says)\s+(?:all |completely |fully |100% )?(?:done|finished|completed?|over|answered|solved|through)\b", re.I)  # fmt: skip
_GET_DONE = re.compile(rf"\b(?:get|have|want|need)\s+{_SET_OF % 'a'}\s+(?:all |completely |to be |fully )?(?:done|finished|completed?|answered|solved|over with|out of the way)\b", re.I)
_TAKES = re.compile(rf"(?P<b>^|\b(?:please|you|and|then|to|just|go)\s+)(?:take|fill (?:out|in)|start and finish|wrap up|clear|sort out|deal with|get (?:through|past)|finish (?:off|up))\s+(?:all of\s+)?{_SET_OF % 'a'}(?!\s+(?:back|out|down|off|to|with|home|picture|screenshot)\b)", re.I)

_COUNT = rf"(?:\d{{1,2}}|{'|'.join(_NUMBERS)})"
_NEXT_N = re.compile(  # "solve next 5", "do the next three and submit": of what is left out
    rf"\b(?P<v>solve|do|answer|finish|complete|keep going (?:for|with)|go on with|continue with)\s+(?:the\s+|these\s+)?(?P<w>next|first)\s+(?P<n>{_COUNT})(?:\s+ones)?(?=\s*(?:$|[,.;!]|(?:and|but|then|for me|on|here|without|please|too|as well|submit\w*|check\w*|no)\b))", re.I)  # fmt: skip
_N_MORE = re.compile(rf"\b(solve|do|answer|finish|complete)\s+({_COUNT}|another {_COUNT})\s+more(?=\s*(?:$|[,.;!]|(?:and|but|then|for me|on|here|without|please)\b))", re.I)
_N_ONES = re.compile(rf"\b((?:next |first |these |those |following ){{0,2}}{_COUNT}(?: more| of (?:these|those))?) ones\b", re.I)
_GET_N = re.compile(rf"\b(?:get|have|want|need)\s+(?P<a>(?:the\s+|these\s+|this\s+)?(?:next\s+|first\s+)?(?:{_COUNT}\s+)?(?:\w+\s+)?(?:questions?|problems?|exercises?))\s+(?:all\s+)?(?:done|finished|answered|solved)\b", re.I)
_THE_ONE = re.compile(r"\b(solve|do|answer|work out|figure out|get)\s+the one (?=(?:on|at|to) (?:the |my )?(?:screen|left|right|top|bottom|page))", re.I)

_SOLVE_ANSWER = re.compile(r"\b(solve|work out|figure out|do) ((?:the|this|that|my) )?answer(s?)\b", re.I)


def _meant(task: str) -> str:
    """ "Solve the answer on my left side of my screen" (21 December, 21:40): the question there.
    And "um, like, knock out these" is "solve these"."""
    task = _CLICKS_THEMSELVES.sub("don't click anything", _UMS.sub(" ", _typed(task)))
    task = _SLANG.sub(lambda m: f"{m['a'] or ''}solve ", task)
    if _SUBMIT.search(task) or _PICKS_ANSWER.search(task):
        task = _N_MORE.sub(r"\1 \2 more questions", task)  # "do three more and submit each"
    task = _NEXT_N.sub(lambda m: f"{m['v'] if m['v'][0] not in 'kgcKGC' or m['v'].lower() == 'complete' else 'solve'} the {m['w']} {m['n']} questions", _N_ONES.sub(r"\1 questions", task))
    task = _THE_ONE.sub(r"\1 the question ", _GET_N.sub(lambda m: f"solve {m['a']}", task))
    # "Keep going until this homework is finished", "get this quiz done", "take this test for me"
    task = _TAKES.sub(lambda m: f"{m['b'] or ''}complete this whole {m['a']}", task)
    task = _GET_DONE.sub(lambda m: f"complete this whole {m['a']}", _UNTIL_DONE.sub(lambda m: f"complete this whole {m['a']}", task))
    return " ".join(_SOLVE_ANSWER.sub(r"\1 \2question\3", task).split())


def relay_to(task: str) -> str:
    """The AI chat on the screen that is to answer the question: "Gemini", or ""."""
    task = _meant(task)
    if re.search(
        rf"\b(?:don'?t|do not|without|never|no)\s+(?:use\s+|using\s+|ask\s+|asking\s+|any\s+)?(?:an?\s+|the\s+)?(?:{_CHAT_NAMES})\b",
        task,
        re.I,
    ):
        return ""  # "don't use AI", "without ChatGPT"
    m = _RELAY.search(task)
    return (
        CHATS[next(v for v in m.groupdict().values() if v).lower()]
        if m
        and re.search(
            r"\b(?:questions?|problems?|exercises?|exams?|quiz(?:zes)?|tests?|homework|worksheets?|(?:solve|answer) (?:this|it|that))\b",
            task,
            re.I,
        )
        else ""
    )


_SENDS = re.compile(
    r"\b(?:press|hit|click|tap)\s+(?:on\s+)?(?:the\s+)?(?:enter|return|send)\b", re.I
)  # to the chat, not on the page
_PICKS_IT = re.compile(r"\b(?:select|pick|choose|click|press|mark)\b", re.I)
_THIS_ONE = re.compile(
    r"\b(?:this|that|current) (?:\w+ ){0,2}?(?:problem|question|exercise|one)\b|\b(?:problem|question|exercise)\s*(?:number\s*)?#?\d+\b|\bsolve (?:this|it|that)\b"
    r"|\b(?:solve|do|answer|put|paste|copy|type|give|show|send)\b.{0,40}?\bthe (?:\w+ )?(?:problem|question|exercise)\b",
    re.I,
)


def tells(task: str) -> bool:
    """ "Solve this problem using Gemini": the question goes to the chat, and
    the user gets its answer in the bubble; nothing on the page is clicked
    (the owner, 21 December). With "select the answer", "submit" or more than
    one question it is an exam to work through."""
    said = _SENDS.sub(" ", _meant(task))
    if _touches_nothing(said):
        said = _NO_CLICKS.sub(" ", said)  # "ask Gemini this question, but don't click anything"
    return bool(
        relay_to(task) and _THIS_ONE.search(said) and not re.search(r"\b(?:essay|email|youtube|video|reddit)\b", said, re.I)
        and not any(rx.search(said) for rx in (_PICKS_IT, _SUBMIT, _ALL, _SOME, _NEXT))
    )  # fmt: skip


_WHICH_ONE = re.compile(r"\b(?:which|what)(?:'s| is)? (?:one|answer|choice|option|letter|the (?:right|correct) (?:one|answer|choice))\b.{0,40}?\b(?:right|correct|question|problem|exercise|this)\b.{0,30}?\b(?:click|select|pick|choose|tap|mark|press)\s+(?:on\s+)?(?:it|that)\b", re.I)
_PICKS_ANSWER = re.compile(
    r"\b(?:select(?:ing)?|pick(?:ing)?|choos(?:e|ing)|click(?:ing)?|tap|press|mark|bubble)\b(?: on| in)?\b.{0,30}?\b(?:answers?|choices?|options?|letter|ones?|it|them)\b"
    # "Put the answer in the box", "type it in": not "type the answer in my notes".
    r"|\b(?:type|enter|put|write|input|fill)\b(?: in| out)?\s+(?:in )?(?:(?:the|my|your|its|all|right|correct|missing|each) ){0,3}(?:answers?|blanks?|box(?:es)?|it|them)\b(?: in(?:to)?(?: (?:the|each|its|that) (?:\w+ )?(?:box(?:es)?|blanks?|field|spaces?))?)?(?=\s*(?:$|[,.;!?]|and\b|but\b|for\b|without\b|to (?:this|the)\b|on (?:this|the) (?:page|screen)\b))",
    re.I,
)
# "Pick the right answer", "fill in the blanks for this question": no "solve" in it.
_JUST_PICKS = re.compile(
    r"^\W*(?:(?:please|now|just|can you|could you|go ahead and)\W+)*(?:select|pick|choose|click(?: on)?|tap|mark|fill in|fill out|enter|type(?: in)?|put in)\s+(?:all )?(?:(?:the|my) )?(?:(?:right|correct|best|missing|proper) )?(?P<a>answer|choice|option|blank|box)(?P<s>e?s)?\b(?!.{0,40}\b(?:note|email|doc|chat|message|file|folder|menu)\b)",
    re.I,
)
# "Do question 4", "numbers 3 to 7", "problems 2, 5 and 6".
_NUMBERED = re.compile(r"\b(?:questions?|problems?|exercises?|numbers?|items?|q|#)\s*(?:numbers?\s*)?#?(\d{1,3})\b((?:\s*(?:,|and|&|or|-|\u2013|to|through|thru)\s*(?:and\s*)?(?:(?:question|problem|number)\s*)?#?\d{1,3}\b(?!\s*(?:%|minutes?|times|points?)))*)", re.I)


def numbered(task: str) -> list[int]:
    """The questions that the user names by their numbers."""
    out: list[int] = []
    for m in _NUMBERED.finditer(_meant(task)):
        out.append(int(m[1]))
        for how, n in re.findall(r"(,|and|&|or|-|\u2013|to|through|thru)\s*(?:and\s*)?(?:(?:question|problem|number)\s*)?#?(\d{1,3})\b", m[2], re.I):
            if how.lower() in ("-", "\u2013", "to", "through", "thru") and out[-1] < int(n) <= out[-1] + 60:
                out += range(out[-1] + 1, int(n) + 1)
            else:
                out.append(int(n))
    return list(dict.fromkeys(out))
_NOT_PICK = re.compile(
    r"\b(?:don'?t|do not|without|never|no need to)\s+(?:\w+\s+)?(?:select|pick|choos|click|tap|press|mark)\w*(?! (?:on )?(?:the )?(?:submit|check))|\b(?:should|would|do|can|could|must) i\b",
    re.I,
)


def picks_one(task: str) -> bool:
    """ "Solve this question on my screen and pick the answer": one question,
    its choice selected, nothing sent in. 21 December, 21:07 and 21:08: it was
    neither an exam nor one to answer in words, and gpt-oss, alone with a
    description of the whole screen, "can't find the question to solve"."""
    task = _meant(task)
    return bool(
        (_THIS_ONE.search(task) or _ON_SCREEN.search(task)) and _PICKS_ANSWER.search(task)
        and not _NOT_PICK.search(task) and not _WRITTEN_OUT.search(task)
    )  # fmt: skip


# What a model is asked when no rule reads it; what it says is put in words that the rules above read (`in_known_words`).
EXAM_PROMPT = """A student talks to the assistant on their computer about questions on the screen (a quiz, homework, IXL, MyLab, an exam). Fill in one line:
count | submit | what | chat

count: all, or a number. "this one and the next" is 2. One question is 1. Keep going, finish it, the whole thing: all.
submit: yes only if they ask to submit, check or turn in the answers. If they say not to, or nothing about it: no.
what: pick when the answer is to be selected, clicked, typed or entered on the page, or the work is to be done for them. tell when they only want to hear the answer or an explanation and nothing clicked.
chat: the AI chat they want asked (Gemini, ChatGPT, Claude, Copilot), or none.
Write no line but: not questions, when it is about something else.

"knock out this whole worksheet for me and turn each one in" = all | yes | pick | none
"what's the answer here, just say it" = 1 | no | tell | none
"do four of these, don't hand anything in" = 4 | no | pick | none
"get chatgpt to do this one and click what it says" = 1 | no | pick | ChatGPT
"write an essay about tests" = not questions
"{task}" ="""
_ABOUT_QUESTIONS = re.compile(
    r"\b(?:questions?|problems?|exercises?|exams?|quiz(?:zes)?|tests?|homework|hw|assignment|worksheet|ixl|my ?(?:math )?lab|pearson|web ?assign|brightspace|canvas|boiler ?exams?|midterm|finals?|practice|problem sets?|pset|answers?)\b",
    re.I,
)
_NOT_QUESTIONS = re.compile(
    r"\b(?:essay|emails?|notes?|youtube|videos?|reddit|folders?|files?|open|find|search|look up|go to|schedule|remind|message|text (?:him|her|them|my)|study guide|flash ?cards?|study|make|create|write)\b", re.I)  # fmt: skip


# "Can you quit the quiz" (23 December, live): the small model made "solve all questions" of it.
_DOES_ELSE = re.compile(
    r"^\W*(?:(?:please|hey|hi|ok|okay|now|just|so|and|then|let'?s|(?:can|could|would|will)\s+(?:you|we|i)|(?:i|we)\s+(?:want|need|'?d\s+like|would\s+like)(?:\s+you)?\s+to|i'?d\s+like(?:\s+you)?\s+to|you\s+can|help\s+me|go\s+ahead\s+and)[\s,]+)*"
    r"(?:quit|close|shut|leave|exit|end|cancel|abandon|drop|delete|remove|print|save|bookmark|share|send|forward|restart|reload|refresh|reset|scroll|zoom|skip|pause|minimi[sz]e|maximi[sz]e|hide|move|drag|resize|switch|rename|copy|download|upload|quiz\s+me"
    r"|get\s+(?:me\s+|us\s+)?(?:out|away|rid|back)|(?:go|take\s+me|bring\s+me)\s+(?:back|away|out|to)|when|where|who|why|how\s+(?:long|many|much|hard|often)|(?:i|we)\s+(?:hate|love|like|failed|passed|have|had|took|got|finished|did|am|was))\b", re.I,
)  # fmt: skip
_BUT_SOLVES = re.compile(r"\b(?:solv\w*|answer(?:s|ed|ing)?|do(?:ing)?|complet\w*|finish(?:ing)?|work(?:ing)?\s+(?:out|through|on)|knock\w*|figure|pick(?:ing)?|select\w*|choos\w*|fill\w*|get\s+(?:\w+\s+){0,4}done|help|submit\w*|turn\s+\w+\s+in)\b", re.I)


def _does_else(task: str) -> bool:
    return (m := _DOES_ELSE.match(task)) is not None and not _BUT_SOLVES.search(task[m.end() :])


def may_be_questions(task: str) -> bool:
    """About questions on the page, in a wording that the rules above do not read."""
    return not _does_else(task) and (
        len(task) <= 400 and not _not_asked(_typed(task)) and _ABOUT_QUESTIONS.search(task) is not None and not _NOT_QUESTIONS.search(task)
        and exam_request(task) is None and not on_screen(task) and not _WRITTEN_OUT.search(task)
    )  # fmt: skip


def in_known_words(task: str, said: str) -> str:
    """The request in words that `exam_request` and `on_screen` read, from the model's line; "" when it does not hold up."""
    line = next((x for x in said.strip().splitlines() if x.strip()), "").strip(' "=')
    parts = [x.strip().lower() for x in line.split("|")]
    if len(parts) != 4 or parts[1] not in ("yes", "no") or parts[2] not in ("pick", "tell"):
        return ""
    count, submit, what, chat = parts
    if count != "all" and not (count.isdigit() and 1 <= int(count) <= 100):
        return ""
    if count not in ("all", "1") and not re.search(rf"\b(?:{count}|{'|'.join(w for w, n in _NUMBERS.items() if str(n) == count) or count}|next|both|couple|another)\b", task, re.I):
        return ""  # a number that nobody said
    if count == "1" and what == "pick" or count == "1" and submits_too(task):
        if re.search(r"\b(?:every|all|whole|entire|each)\b", task, re.I):
            count, what = "all", "pick"  # "go through this whole practice" came back as one question
    chat = CHATS.get(chat, "") if chat and chat != "none" and re.search(rf"\b{re.escape(chat.split()[0][:4])}", task, re.I) else ""
    sends = submit == "yes" and submits_too(task)  # the word for it has to be the user's
    using = f" using {chat}" if chat else ""
    if what == "tell" or _touches_nothing(_typed(task)):
        steps = " step by step" if re.search(r"\b(?:explain\w*|steps?|how|why|teach|walk|understand)\b", task, re.I) else ""
        return f"Solve this question on my screen{using}{steps}"
    end = " and submit each one" if sends else ""
    if count == "all":
        return f"Solve every question on this page{using}, select the answers{end}"
    if count == "1":
        return f"Solve this question on my screen{using}, select the answer{' and submit it' if sends else ''}"
    return f"Solve the next {count} questions on this page{using}, select the answers{end}"


async def in_other_words(provider, task: str) -> str:
    """`task` in words that the rules read, by one short question to the small model; "" when it is something else."""
    said = ""
    with suppress(Exception):
        async with asyncio.timeout(20):
            async for chunk in provider.stream([Message("user", EXAM_PROMPT.format(task=task.replace('"', "'")))], max_tokens=24):
                said += chunk
    return in_known_words(task, said)


_EXPLAINS = re.compile(r"\b(?:explain\w*|walk(?:ing)? me through|show me how|teach me|help me understand|how (?:do i|to|would (?:i|you)) (?:solve|do|answer|work out))\b", re.I)
_WHOLE = re.compile(
    rf"\b(?:this|the|my|that|a|these|entire|whole)\s+(?:[\w'-]+\s+){{0,4}}?{_SET}\b(?!\s+(?:question|problem|exercise|answer|page|review|prep|schedule|date|grade|score)\b)"
    r"|\b(?:do|finish|solve|complete|answer)\s+(?:[\w'-]+\s+){0,3}?(?:brightspace|my ?(?:math )?lab|ixl|homework|quiz)\b",
    re.I,
)


def _whole(task: str) -> bool:
    """ "Finish this quiz": all of it, unless one question is named."""
    if re.search(r"\b(?:these|those|the|my) (?:[\w'-]+ ){0,3}?(?:questions|problems|exercises)\b", task, re.I) and not _SOME.search(task):
        return True  # "solve these exercises and submit"
    if re.search(r"\b(?:solve|do|answer|finish|complete) (?!(?:any|some|no|other|for)\b)(?:[\w'-]+ ){0,3}?(?:questions|problems|exercises)\b(?! (?:about|from|on) (?!(?:this|the|my) (?:page|screen|quiz|test)))", task, re.I) and not _SOME.search(task):
        return True  # "do exam questions, no submit"
    return _WHOLE.search(task) is not None and not re.search(
        r"\b(?:this|that|the|one|current|a) (?:\w+ ){0,2}?(?:question|problem|exercise)\b(?! set)|\bthis one\b|\bstudy\b(?! plan)|\b(?:for|about|on) (?:my|the|a) (?:\w+ ){0,3}?(?:quiz|test|exam|midterm)\b", task, re.I)


_NOT_THESE = r"\b(?:essay|email|note|youtube|video|google|reddit|(?:make|create|write|generate) (?:me )?(?:an?|some|\d+|more|practice)|study guide|flash ?cards?|remind me (?:to (?!submit|check|turn|hand)|about|tomorrow|tonight|at|on|in|later)|remind me$|reminder|timer|alarm|calendar|lab (?:report|write-?up|notebook|partner|manual|safety)|test (?:tubes?|drive|results?|email|page)|laundry)\b"


# "Don't do the quiz", "stop solving the exam", "did you solve this question?" (23 December: the first ones started it).
_NOT_ASKED = re.compile(
    rf"^\W*(?:(?:please|hey|ok(?:ay)?|no|wait|um+|uh+|actually|just)\W+)*(?:(?:do not|don'?t|dont|never|i (?:do not|don'?t|didn'?t) (?:want|need|ask)(?: you)? to)\s+(?:you\s+|ever\s+|start\s+(?:to\s+)?)?(?:solv\w+|do|doing|answer\w*|complete|finish|tak(?:e|ing)|work on|go through|touch)"
    rf"|(?:stop|quit|cancel|pause|abort)(?: (?:solving|doing|answering|working on|taking|going through|with))?)\s+(?:any |all |every |each )?(?:(?:of )?(?:the|this|that|my|these|those|any|more)\s+)?(?:[\w'-]+\s+){{0,2}}?(?:questions?|problems?|exercises?|{_SET})\b"
    r"|^\W*(?:did|have|has|why (?:did|have|are|were|do)|when did|how come|didn'?t|haven'?t|weren'?t|were|was) (?:you|we|i|it|that)\b(?!.*\bcan you\b)",
    re.I,
)


def _not_asked(task: str) -> bool:
    """ "Don't do the quiz": but "do not answer the problem. Turn it into text and put it into Gemini" goes on to ask for it."""
    m = _NOT_ASKED.search(task)
    return m is not None and not relay_to(re.sub(r"^[^.,;!?]*", "", task[m.end() :]))


def exam_request(task: str) -> tuple[float, bool] | None:
    """(how many questions, whether to submit them) for a request to work
    through questions on the page; None for anything else, one question
    included, unless a chat is to answer it (`tells`)."""
    task = _meant(task)
    if _not_asked(task):
        return None
    if _EXPLAINS.search(task) and not relay_to(task) and not submits_too(task) and not _PICKS_IT.search(task):
        return None  # "walk me through how to solve these five": in words, nothing is clicked
    if only_tells(task) and not relay_to(task):
        return None  # on_screen: the answer in words
    if tells(task):
        return 1, False
    if relay_to(task) and _touches_nothing(task):
        return None  # "ask Gemini all the questions, but don't click anything"
    if relay_to(task) and _PICKS_IT.search(_SENDS.sub(" ", task)):
        submits = submits_too(task)
        many = _ALL.search(task) or re.search(
            r"\b(?:go|press|click|then)\s+(?:to\s+)?(?:the\s+)?next\b|\bnext (?:one|question|problem)\b", task, re.I
        )
        if m := _SOME.search(task):
            n = _NUMBERS.get(m[1].lower()) or (int(m[1]) if m[1].isdigit() else 0)
            if 1 < n <= 100:
                return n, submits
        return (math.inf if many or _whole(task) else 1), submits
    if (m := _JUST_PICKS.search(task)) and not _WRITTEN_OUT.search(task) and not any(rx.search(task) for rx in (_ALL, _SOME, _NEXT)):
        return (math.inf if m["s"] and m["a"].lower() != "blank" and re.search(r"\bpage|screen|quiz|test|exam|here|all\b", task, re.I) else 1), submits_too(task)
    if _WHICH_ONE.search(task) and not _NOT_PICK.search(task) and not re.search(_NOT_THESE, task, re.I):
        return 1, submits_too(task)
    if (names := numbered(task)) and re.search(r"\b(?:do|doing|answer|complete|finish)\b", task, re.I) and not re.search(_NOT_THESE, task, re.I) and not _WRITTEN_OUT.search(task) and not re.search(r"\bwhat|how\b", task, re.I):
        return len(names), submits_too(task)
    if len(names) > 1 and re.search(_SOLVES, task, re.I) and not re.search(_NOT_THESE, task, re.I) and not _WRITTEN_OUT.search(task):
        return len(names), submits_too(task)
    if not re.search(_SOLVES, task, re.I) and not _JUST_PICKS.search(task) or re.search(_NOT_THESE, task, re.I):
        return None
    if not re.search(r"\b(?:problems?|questions?|exercises?|exams?|quiz(?:zes)?|tests?|homework|worksheet|assignment|ixl|my ?(?:math )?lab|(?:this|the|my|that) (?:[\w'-]+ ){0,4}?" rf"{_SET}" r"|(?:solve|answer) (?:this|it|that|these|those)(?=\W*(?:$|,|and\b|then\b))|(?:solve|answer|do|complete|figure out|work out|get) (?:this|that) one)\b", task, re.I):
        return None
    submits = submits_too(task)
    # "The next five, and submit each one": each of those five
    if _ALL.search(re.sub(r"\b(?:submit\w*|check|turn in|hand in|(?:hit|click|press) (?:submit|check)(?: \w+)?)\s+(?:for |on |after |in )?(?:each|every|all)(?: (?:one|of (?:them|those|these)|answers?|time))*", "submit", task, flags=re.I) if _SOME.search(task) else task):
        return math.inf, submits
    if m := _SOME.search(task):
        n = _NUMBERS.get(m[1].lower()) or (int(m[1]) if m[1].isdigit() else 0)
        if 1 < n <= 100:
            # "This problem, then the next three" are four.
            first = re.search(r"\b(?:this|the|that) (?:one|problem|question|exercise)\b", task[: m.start()], re.I)
            return n + bool(first and re.search(r"\bnext\b", m[0], re.I)), submits
    if _NEXT.search(task):
        return 2, submits
    if _whole(task):
        return math.inf, submits
    if submits and _PICKS.search(task) or submits and re.search(r"(?:\band|\bthen|,)\s+(?:then\s+)?(?:(?:hit|click|press|tap)\s+(?:on\s+)?(?:the\s+)?)?(?:submit|check)", task, re.I):
        return 1, True
    return (1, False) if picks_one(task) else None


@dataclass
class Exam:
    count: float
    submits: bool
    stage: str = "read"
    number: int | None = None  # of the question that is open
    shots: list[Frame] = field(default_factory=list)  # the question, when it is longer than the screen
    pages: list[list[dict]] = field(default_factory=list)  # the controls of each of its screens, for its own words
    letter: str = ""
    text: str = ""  # of the choice
    why: str = ""  # the solution in short
    tries: int = 0
    scrolled: int = 0
    lost: int = 0
    before: Frame | None = None
    clicked: tuple[Frame, int, int] | None = None  # the screen when a choice was clicked, and where
    at: tuple[int, int] | None = None  # the last choice clicked: it is in the exam's window
    submit_at: tuple[int, int] | None = None  # where Submit was clicked: in the exam's window too
    done: list[tuple[int | None, str, str, str, str]] = field(
        default_factory=list
    )  # number, letter, text, how it went, why
    via: str = ""  # the AI chat on the screen that answers, not the solver ("Gemini")
    asked: str = ""  # the question as typed into it
    waited: float = 0.0  # when it was sent
    asks: int = 0  # times the same question went to the chat again: it gave no answer
    returns: int = 0  # times Return was pressed again for it: the text still stood in the field
    address: str = ""  # the page's, when its Next was pressed
    lost_ask: bool = False  # the last time, the chat never got it
    resend: bool = False  # the next relay types `asked` again, without copying the page
    figure: bool = False  # the question has graphs or pictures: the chat gets screenshots of it
    pictures: int = 0  # of the open question, pasted into the chat
    parts: list[Frame] = field(default_factory=list)  # the screens of a question in words that goes on below, to copy it
    stem: list[str] = field(default_factory=list)  # the question's own words, as the app lists them: are they still there?
    long: bool = False  # the choices went on below the screen, as sheet.py saw
    sends: int = 0  # times Submit was pressed for it
    told: set[str] = field(default_factory=set)  # what the page said before Submit
    pasted: tuple[Frame, tuple[int, int], int] | None = (
        None  # the screen before the last paste, the chat's field, the controls around it
    )
    repasted: bool = False  # the last picture was pasted a second time
    field: tuple[int, int] | None = None  # where the chat's text field was last
    seen: Frame | None = None  # the screen before the last scroll: the same after it, the page ends there
    hunts: int = 0  # scrolls to bring the choice onto the screen
    ways: int = 0  # scrolls to find the way to the next question
    tell: bool = False  # the user only wants to know the chat's answer: nothing on the page is clicked
    copied: str = ""  # the question as it was read, with its choices
    fills: bool = False  # this page fills the circle of the selected choice

    def next_question(self, number: int | None) -> None:
        self.number, self.shots, self.stage, self.letter = number, [], "read", ""
        self.tries = self.scrolled = self.lost = self.asks = self.pictures = self.hunts = self.ways = 0
        self.resend, self.figure, self.seen, self.clicked = False, False, None, None
        self.pasted, self.repasted, self.parts = None, False, []
        self.returns, self.lost_ask = 0, False
        self.stem, self.sends, self.told, self.pages = [], 0, set(), []


SOLVE_PROMPT = """The screenshot{s} show{v} a question with answer choices (the user is practising). Solve it. Read every number and sign exactly as printed. Work it out step by step and check the result against the choices.
If a choice or a part of the question is cut off at the bottom of the screen so that you cannot answer, reply only: MORE
Otherwise end your reply with exactly these three lines:
WHY: <the solution in one to three short sentences, no second thoughts>
CHOICE: <the letter of the right choice; if the choices have no letters, count them: A for the first>
TEXT: <that choice, as it is printed>"""


async def solve_choice(provider, shots: list[Frame], seconds: float, tokens: int, text: str = "") -> tuple[str, str, str] | None:
    """(letter, its text, the solution in short); ("MORE", "", "") when part of it is off the screen; None without an answer.
    With `text`, the question in the page's own words, no picture is looked at."""
    import asyncio
    import copy

    from ..types import Message

    many = len(shots) > 1
    prompt = SOLVE_PROMPT.format(s="s" if many else "", v="" if many else "s")
    if many:
        prompt += "\nThe screenshots are the same page, further down each time."
    said = ""
    model = copy.copy(provider)
    try:
        async with asyncio.timeout(seconds):
            if text or getattr(model, "describes", False):
                # It reads no pictures: the 4B writes the question out (brain/described.py).
                from .described import TEXT_SOLVE_PROMPT

                text = text or await model.text_of(shots)
                if not text:
                    return None
                prompt, shots = TEXT_SOLVE_PROMPT.format(text=text), []
            async for chunk in model.stream([Message("user", prompt)], images=shots, max_tokens=tokens):
                said += chunk
    except TimeoutError:
        pass
    except Exception:
        return None
    return read_choice(said)


def read_choice(said: str) -> tuple[str, str, str] | None:
    plain = said.replace("*", "")
    picked = re.findall(r"^\s*CHOICE:\s*\(?([A-Ja-j])\b", plain, re.M)
    if not picked:
        return ("MORE", "", "") if re.search(r"^\s*MORE\b", plain, re.M) else None
    text = re.findall(r"^\s*TEXT:\s*(.+)$", plain, re.M)
    why = re.findall(r"^\s*WHY:\s*(.+?)(?=^\s*CHOICE:)", plain, re.M | re.S)
    shown = re.sub(r"^\(?[A-Ja-j][).:]\s+", "", text[-1].strip()) if text else ""
    return picked[-1].upper(), shown[:120], " ".join(why[-1].split())[:500] if why else ""


NUMBER_PROMPT = """Look at the screenshot. Is one question of an exam, quiz or homework open, with its text to read? If so, what number does its heading have (such as "Question 4")? Not the list at the side. Reply with only the number; reply 0 if a question without a number is open; reply none if no question is open."""
PICKED_PROMPT = """The screenshot shows a question with answer choices. Which choice is selected now: its circle or box is filled in, or it is highlighted? Reply with only its letter (A for the first choice), or none if no choice is selected."""
AFTER_PROMPT = """An answer to the question on this page was just sent in. What does the page show now? Reply with one word.
dialog: a window in front of the page asks the user something
right: it says the answer is correct (the chosen answer is green)
wrong: it says the answer is incorrect (the chosen answer is red, or another one is marked as the right one)
sent: it was sent in, but the page does not say whether it is right
open: nothing was sent in, the Submit button is still there"""
DIALOG_PROMPT = """A window in front of the page asks the user something. What does it ask, in one short sentence? Then its buttons. Reply like this: <what it asks> | <button>, <button>"""
BUTTON_PROMPT = """Is there a button on this screenshot that {what}? Not the list at the side and no link. Reply with only the words on it, or describe it in a few words if it has only a picture on it (such as: the round arrow at the top right). Reply none if it is not on the screenshot."""

# One question is sent in, never the whole exam.
SUBMITS = re.compile(
    r"\W*(?:submit(?: (?:my |your |this )?(?:answer|question|response))?|check(?: (?:my |your |this )?answer| it)?|confirm(?: answer)?|grade(?: it)?)\W*",
    re.I,
)
AGAIN = re.compile(r"\W*(?:retry|try again|reset|redo)\W*", re.I)  # Boilerexams after Submit: Retry, Next
GOES_ON = re.compile(
    r"\W*(?:next(?: (?:question|problem|exercise|page))?|go to (?:the )?next(?: \w+)?|continue)\W*", re.I
)
A_QUESTION = re.compile(r"\W*(?:question|problem|exercise|q)\s*#?(\d{1,3})\b(?!\s*(?:of|/|points?))", re.I)
# Not a question: it ends the whole exam, or leaves it.
ENDS_ALL = re.compile(r"\b(?:all|finish|end|exam|quiz|test|attempt|everything|exit|quit|leave|home)\b", re.I)


async def question_number(provider, frame: Frame) -> int | None:
    """The number of the open question; 0 when it has none, None when no question is open."""
    said = (await _ask(provider, NUMBER_PROMPT, frame, 8)).lower()
    m = re.search(r"\d+", said)
    return int(m[0]) if m and "none" not in said else None


def a_sentence(name: str, letter: str) -> bool:
    """A control named "A spherical balloon is inflating ..." is the question,
    not choice A: "A" and "I" are words too. 21 December, Boilerexams: the
    question text was clicked for A twice, and nothing was selected."""
    m = re.match(rf"\W*{letter}\s+(.*)", name, re.S)
    if not m:
        return False  # "A." or "(A)": a label
    words = m[1].split()
    return len(words) >= 10 or (len(words) >= 4 and m[1].rstrip().endswith("?"))


def last_choice(texts: list[str], letters: re.Pattern) -> str:
    """The last of the choices A, B, C ... that a page has, from all of its
    text, also below the screen; "" when it names no such row."""
    last = ""
    for text in texts:
        m = letters.match(" ".join(text.split()))
        if m and m[1] == (chr(ord(last) + 1) if last else "A") and not a_sentence(text, m[1]):
            last = m[1]
    return last if last > "A" else ""


_SMALL_ROW = (re.compile(r"\W*([a-j])[.):](?: |$)"), re.compile(r"\W*([1-9])[.):](?: |$)"))


def small_row(texts: list[str]) -> list[str]:
    """The choices of a page that calls them a. b. c. or 1. 2. 3.; [] when it names no such row. Numbers are choices only
    right after a question: they are the questions themselves on a worksheet."""
    texts = [" ".join(t.split()) for t in texts]
    for rx, first in zip(_SMALL_ROW, "a1"):
        row, before = [], ""
        for text in texts:
            m = rx.match(text)
            if m and m[1] == chr(ord(first) + len(row)) and (row or first == "a" or before.endswith("?")):
                row.append(text)
            before = text
        if len(row) > 2:
            return row
    return []


def filled(frame: Frame, spot: tuple[int, int]) -> bool | None:
    """Whether the circle with a choice's letter at `spot` has a colour of its
    own, unlike the box around it: the choice is selected. The 4B, asked which
    one is, said A for a page with none selected, and A with B selected (21
    December, 21:41). None when it cannot be told."""
    x, y = spot
    r = max(6, round(frame.width * 0.008))  # the circle's own radius on Boilerexams is 0.013 of the screen's width
    try:
        with Image.open(BytesIO(frame.jpeg)) as im:
            k, im = im.width / frame.width, im.convert("RGB")
            if not (r < x < frame.width - 4 * r and r < y < frame.height - r):
                return None

            def colour(x0, x1):
                part = im.crop((round(x0 * k), round((y - r) * k), round(x1 * k), round((y + r) * k)))
                return [sorted(band.getdata())[part.width * part.height // 2] for band in part.split()]

            inside, beside = colour(x - r, x + r), colour(x + 2 * r + 2, x + 3 * r)
    except (OSError, ValueError, IndexError):
        return None
    return max(abs(a - b) for a, b in zip(inside, beside)) >= 40


def changed_near(a: Frame, b: Frame, y: int, share: float = 0.06, sides: tuple[int, int] | None = None) -> bool:
    """Whether the band of the screen around height `y` looks different: a
    choice that is selected fills its circle or colours its box. Clicking the
    question text changes nothing there. The whole screen made small, as
    same_picture does, misses one circle. `sides`: only from there to there
    across; the chat beside the exam changes by itself."""
    left, right = sides or (0, a.width)
    if (a.width, a.height) != (b.width, b.height):
        return True
    top, bottom = max(0, y - round(a.height * share)), min(a.height, y + round(a.height * share))
    if bottom <= top:
        return True
    try:
        bands = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                k = im.height / f.height  # the picture may be smaller than the frame's size
                band = im.convert("L").crop(
                    (round(left * k), round(top * k), round(right * k), max(round(top * k) + 1, round(bottom * k)))
                )
                bands.append(band.resize((max(8, round(256 * (right - left) / a.width)), 24)))
    except OSError:
        return True  # not known: as if it changed, and the model looks
    differ = ImageChops.difference(*bands).point(lambda v: 255 if v > 40 else 0)
    return sum(differ.histogram()[255:]) >= 8


def cut(frame: Frame, area: tuple[int, int, int, int]) -> Frame | None:
    """That part of the screen as a frame of its own: what a model is to look
    at when a chat is beside the exam. None when it cannot be cut."""
    x, y, w, h = area
    try:
        with Image.open(BytesIO(frame.jpeg)) as im:
            k, buf = im.width / frame.width, BytesIO()  # the picture may be smaller than the frame's size
            im.convert("RGB").crop((round(x * k), round(y * k), round((x + w) * k), round((y + h) * k))).save(
                buf, "JPEG", quality=92
            )
    except (OSError, ValueError, SystemError):
        return None
    return replace(frame, jpeg=buf.getvalue(), width=w, height=h)


def moved(a: Frame, b: Frame, area: tuple[int, int, int, int] | None = None) -> bool:
    """Whether a scroll moved the page in `area`: any line of text at another
    place. On a dark page with little on it, same_picture sees no difference."""
    if (a.width, a.height) != (b.width, b.height):
        return True
    x, y, w, h = area or (0, 0, a.width, a.height)
    try:
        small = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                k = im.width / f.width
                small.append(
                    im.convert("L")
                    .crop((round(x * k), round(y * k), round((x + w) * k), round((y + h) * k)))
                    .resize((256, 256))
                )
    except (OSError, ValueError):
        return True
    differ = ImageChops.difference(*small).point(lambda v: 255 if v > 30 else 0)
    return differ.histogram()[255] >= 150


def shows_more(a: Frame, b: Frame, area: tuple[int, int, int, int]) -> bool:
    """Whether something the size of a small picture is new in `area`: the
    chat shows a pasted screenshot at its text field. A text cursor or a line
    around the field is not enough."""
    if (a.width, a.height) != (b.width, b.height):
        return True
    x, y, w, h = area
    try:
        parts = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                k = im.width / f.width
                parts.append(
                    im.convert("L")
                    .crop((round(x * k), round(y * k), round((x + w) * k), round((y + h) * k)))
                    .resize((max(1, w // 4), max(1, h // 4)), Image.Resampling.BOX)
                )
    except (OSError, ValueError):
        return True  # not known
    differ = ImageChops.difference(*parts).point(lambda v: 255 if v > 12 else 0)
    return differ.filter(ImageFilter.MinFilter(3)).histogram()[255] >= 6  # 3 x 3 of them side by side: no thin line


async def picked(provider, frame: Frame) -> str:
    said = await _ask(provider, PICKED_PROMPT, frame, 6)
    m = re.match(r"\W*([A-J])\b(?!\w)", said)
    return m[1] if m else ""


_LEADS_THERE = re.compile(r"\b(?:quiz(?:zes)?|exams?|tests?|attempts?|questions?|problems?|exercises?|homework|assignments?|worksheets?|modules?|lessons?|true or false|select one|submit|answers?|solve|points?|score|check|calculate|evaluate|simplify|graph|unit|chapter)\b", re.I)
_LEADS_ON = re.compile(r"\W*(?:start|begin|resume|launch|continue|next|take|go on)\b(?:\W+\w+){0,3}\W*", re.I)
_A_QUESTION = re.compile(r"(?:^|[.!?:)]\s+)(?:\d+\W+)?(?:what|which|who|whom|whose|when|where|why|how|is|are|was|were|do|does|did|can|could|will|would|has|have|if|in|on|for|according)\b[^.!?]*\?", re.I)


def none_here(lines: list[str]) -> bool:
    """No question on this page, and nothing that may lead to one."""
    return not any(_LEADS_THERE.search(t) or _LEADS_ON.fullmatch(t) or _A_QUESTION.search(t) or "___" in t for t in lines)


async def after_submit(provider, frame: Frame) -> str:
    said = (await _ask(provider, AFTER_PROMPT, frame, 6)).lower()
    return next((w for w in ("dialog", "right", "wrong", "sent", "open") if w in said), "open")


async def what_it_asks(provider, frame: Frame) -> tuple[str, str]:
    asks, _, buttons = (await _ask(provider, DIALOG_PROMPT, frame, 80)).partition("|")
    return asks.strip(' ."')[:160], buttons.strip(' ."')[:120]


async def button(provider, frame: Frame, what: str) -> str:
    said = (await _ask(provider, BUTTON_PROMPT.format(what=what), frame, 24)).strip("\"'`“”. ")
    return "" if not said or said.lower().startswith("none") else said[:80]


WORDS_PROMPT = """This is a small part of a web page. Which words are on the button in the middle of it? Reply with only those words, or none if there is no button in the middle."""


async def button_there(provider, frame: Frame, spot: tuple[int, int], names: re.Pattern) -> bool:
    """Whether a button named so is where the model pointed. 21 December,
    question 5: with Submit still far below, the 4B named it all the same, and
    a spot in the chat's window was clicked for it."""
    # Its middle is the spot, also at the window's edge, and it is hardly wider than one button. 22 December: 260 px,
    # moved in from the edge, had Retry in the middle and Next at its side; Next was "not there", and the page was scrolled.
    w = max(40, min(65, spot[0], frame.width - spot[0]))
    h = max(20, min(34, spot[1], frame.height - spot[1]))
    part = cut(frame, (spot[0] - w, spot[1] - h, 2 * w, 2 * h))
    if part is None:
        return True  # not known
    said = await _ask(provider, WORDS_PROMPT, part, 12)
    return not said or bool(names.fullmatch(said))


def plain_maths(text: str) -> str:
    """Without the LaTeX that gpt-oss writes now and then: \\(\\cos x = k\\)."""
    text = re.sub(
        r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}",
        r"(\1)/(\2)",
        re.sub(r"\\[()\[\]]|\$\$?(?=\S)|(?<=\S)\$", "", text) if "\\" in text else text,
    )
    text = re.sub(r"\\(?:text|mathrm|mathbf|vec)\{([^{}]*)\}", r"\1", re.sub(r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)", text))
    text = re.sub(r"\\(?:cdot|times)\s*", "* ", re.sub(r"\\[,;!]|\\(?:left|right)(?![a-z])", "", text))
    return " ".join(re.sub(r"\\([A-Za-z]+)", r"\1", text).split())


def report(exam: Exam, end: str = "") -> str:
    """What the user reads at the end: every question with its answer."""
    rows = []
    for i, (number, letter, text, went, why) in enumerate(exam.done, 1):
        mark = {"right": " Correct.", "wrong": " The page marked it wrong."}.get(went, "")
        text = re.sub(rf"^{re.escape(letter)}(?!\w)[).:]?\s*", "", plain_maths(text)).rstrip(". ")
        if re.search(r"\b(?:as )?(?:described|written|shown) above\b", text, re.I):
            text = ""  # a graph: the solver had it as words
        rows.append(
            f"Question {number or i}: {letter}{f', {text}' if text else ''}.{mark}"
            + (f"\n{plain_maths(why)}" if why else "")
        )
    return "\n\n".join([*rows, *([end] if end else [])])


COPY_PROMPT = """The screenshot shows a question with answer choices. Copy the question and every answer choice, exactly as printed. If there is an AI chat beside it, copy nothing from the chat. Write maths in plain text: fractions as (top)/(bottom), powers as x^3, square roots as sqrt(x), limits as lim x->inf. Read every sign and power exactly. For a choice that is a graph or a picture, write [picture]. Reply in one line like this, and nothing else:
<the question> A) <choice> B) <choice> C) <choice> ..."""
# 21 December, 13:53: the first letter on the screen was clicked while Gemini still wrote; now the
# reply must have stopped (steps._exam_wait). 16:30, the owner: a worked solution on the screen takes
# a minute; only the answer.
ASK_LINE = " Which choice is correct? Reply with only this line and nothing else: Final answer: <letter>"
FIGURE_LINE = " The screenshot shows the question with its figure."
NO_TEXT = "Solve the question on the exam page."  # it could not be copied: only the screenshots


def figure_line(pictures: int) -> str:
    if pictures < 2:
        return FIGURE_LINE
    return f" The {pictures} screenshots show the question with all its choices, one part of the page after the other."


_FINAL = re.compile(r"\bfinal answer\s*(?:is\s*)?[:\-]?\s*\**\s*\(?([A-J])\b\)?", re.I)
# Gemini's button while it writes ("Stop response"); ChatGPT's and Claude's too.
CHAT_BUSY = re.compile(r"\W*stop(?: (?:response|responding|generating|answering|streaming))?\W*", re.I)
# The question shows something to look at: Gemini gets a screenshot of the page with it.
# 23 December: "one marble is drawn at random" is in words: two screenshots of it went to the chat.
SHOWS = re.compile(
    r"\b(?:graphs?|graphed|(?<!significant )figures?|pictures?|diagrams?|plots?(?! of land)|plotted|sketch(?:ed)?"
    r"|drawn(?= (?:below|above|here|to scale|as (?:shown|follows)|on the|in the (?:figure|picture|diagram|plane|graph|margin))|\s*[:.]?\s*$)|(?<=as )drawn"
    r"|images?(?! (?:of (?:\S+ ){1,5})?under\b)|shown(?! (?:that|to be)\b)|shaded|(?<!at a )(?<!at the )(?<!on a )(?<!round )table(?! tennis)|contour maps?|illustrat\w+|depict\w*)\b",
    re.I,
)
# 21 December, 19:46: "Choose the correct contour map (level curves of f): A) B) C) D) E)" went to
# Gemini as text. A choice without words is a picture (or is cut off): that needs no list of words.
_LABEL = re.compile(r"(?<![\w(])\(?([A-J])\)")
_ANSWER = re.compile(
    r"\b(?:answer|correct (?:answer|choice|option)(?: is)?|the answer is)\s*(?:is\s*)?[:\-]?\s*\**\(?([A-J])\b\)?", re.I
)


def _wordless(text: str) -> list[tuple[int, int]]:
    """Where the choices without words are: "A)" and then "B)", or
    "A) [picture]". Only labels in their order: the "I." of a choice
    "A) I. does not exist, II. 0" is no label."""
    labels, want = [], "A"
    for m in _LABEL.finditer(text):
        if m[1] == want:
            labels.append(m)
            want = chr(ord(want) + 1)
    ends = [m.start() for m in labels[1:]] + [len(text)]
    return [
        (m.start(), end)
        for m, end in zip(labels, ends)
        if re.fullmatch(r"\s*(?:\[[^\]]*\]?)?[\s.,;]*", text[m.end() : end])
    ]


def needs_picture(text: str) -> bool:
    """The question cannot be answered from its words alone."""
    return bool(SHOWS.search(text) or "[picture" in text.lower() or _wordless(text))


def only_words(text: str) -> str:
    """Without the choices that have no words: they are in the screenshots."""
    for start, end in reversed(_wordless(text)):
        text = text[:start] + text[end:]
    return " ".join(text.split())


# The page after the last question. 23 December: "You finished the exam" was no question, so "back" was pressed, twice.
FINISHED = re.compile(
    r"\byou(?:'ve| have)? (?:now )?(?:finished|completed|reached the end)\b|\b(?:exam|quiz|test|assignment|practice|set) (?:is )?(?:now )?(?:complete[d]?|finished|over|submitted)\b"
    r"|\byour (?:final )?(?:score|grade|result)s?\b|\byou (?:scored|got \d+)\b|\bend of (?:the |this )?(?:exam|quiz|test|questions|practice)\b|\bno more questions\b|\ball questions (?:answered|done|completed)\b"
    r"|^\W*(?:(?:you(?:'re| are) )?all (?:done|finished)|that(?:'s| is) (?:all|it|the end)|congratulations|(?:quiz |exam |test |practice )?(?:results|summary)|thank you for (?:taking|completing)|review (?:your )?answers|nice work|great (?:work|job))\b",
    re.I,
)


# What a page says beside a question changes while the question stays: the time left, "Not yet answered".
STATUS = re.compile(r"\d:\d\d|\b(?:answered|saved|remaining|time left|left to|score|points?|marked|attempts?|progress|completed?|min(?:utes)?|sec(?:onds)?)\b|\d\s*%", re.I)
# ... and what it says once an answer went in.
TAKEN = re.compile(r"\b(?:correct|incorrect|wrong|right answer|well done|great job|good job|nice (?:work|job)|not quite|try again|(?:answer|response) (?:was |has been |is )?(?:submitted|recorded|saved|received)|your answer|explanation|solution)\b", re.I)


def cut_off(text: str) -> bool:
    """Words alone, and only the last choice has none: "A) 3 B) 4 C)". The screen ended there; it is no picture."""
    bare = _wordless(text)
    return len(bare) == 1 and bare[0][0] > 0 and bare[0][1] == len(text) and not SHOWS.search(text) and "[picture" not in text.lower() and bool(re.search(r"(?<![\w(])A\)\s*[^\s\[]", text[: bare[0][0]]))


def one_choice(text: str) -> bool:
    """"... A) 3": no question has a single choice. The others are below the screen."""
    return len(re.findall(r"(?<![\w(])[A-J]\)", text)) == 1 and has_choices(text)


FURTHER_DOWN = "\nThe screenshots are the same page, further down each time. What two of them show is copied once."


async def copy_question(provider, frame: Frame | list[Frame], seconds: float = 120.0) -> str:
    prompt = COPY_PROMPT + (FURTHER_DOWN if isinstance(frame, list) else "")
    said = " ".join((await _ask(provider, prompt, frame, 500, seconds)).split()).strip("\"'` ")
    said = re.sub(r"^<\s*((?:question|problem|exercise|q)\s*#?\d{1,3})\s*>\s*", r"\1: ", said, flags=re.I).lstrip(
        "<> "
    )  # the form of the reply has <the question>  # "<Question 1>" from the form of the reply
    said = clean_copy(said)
    return "" if len(said) < 12 or not re.search(r"\bA[).:]", said) or said.lower().startswith("none") else said[:1500]


_A_LABEL = re.compile(r"\(?([A-J])[).:]?")
_NUMBER_HEAD = re.compile(r"\W*(?:question|problem|exercise)\s*#?\s*\d{1,3}(?:\s*(?:of|/)\s*\d+)?\W*", re.I)


# In the name of a button a power or a fraction may have lost its form: 2^3 is "23", 1/3 is "1 3", x^2 is "x2".
_MAY_BE_MATHS = re.compile(r"\d{3}|^(?!10$)\d\d+$|[a-z]\d|\b\w\s+\w\b(?!\w)|\d\s+\d|[\u2061-\u2064]|(?:^|\s)[^\w\s](?:\s|$)", re.I)


def _named_choices(placed: list[dict]) -> list[tuple[dict, str]]:
    """The choices by the names of their buttons ("A 3/8"): Safari lists nothing inside a radio button. [] when one
    of them is not certain."""
    found = []
    for el in sorted((el for el in placed if el.get("role") == "AXRadioButton"), key=lambda e: e["y"]):
        m = re.fullmatch(r"\(?([A-J])[).:]?\s+(\S.*)", " ".join(str(el.get("title") or el.get("label") or "").split()))
        if not m or m[1] != chr(ord("A") + len(found)) or _MAY_BE_MATHS.search(m[2]) or found and abs(el["x"] - found[0][0]["x"]) > 14:
            return []
        found.append((el, m[2]))
    return found if len(found) > 1 else []


def joined(screens: list[list[dict]]) -> list[dict]:
    """The controls of one page seen in parts, further down each time, as if all of it had been on the screen; [] when
    two parts have too little in common to tell how far it was scrolled. 23 December: the 4B took 20 to 45 s to read a
    question from two or three screenshots, and the right choice was not among what it saw."""

    def key(el):
        said = " ".join(str(el.get("title") or el.get("label") or el.get("value") or "").split())  # a choice's value is "0"
        return (el.get("role"), said, el["x"], el["w"]) if said else None

    placed = [[el for el in part if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))] for part in screens]
    out = [dict(el) for el in placed[0]] if placed else []
    for later in placed[1:]:
        known: dict = {}
        for el in out:
            if (k := key(el)) is not None:
                known.setdefault(k, []).append(el)
        gaps = collections.Counter(at[0]["y"] - el["y"] for el in later if (at := known.get(key(el))) and len(at) == 1)
        still = gaps.pop(0, 0)
        if not gaps:
            if still and all(key(el) in known for el in later):
                continue  # the page did not move
            return []
        near = {gap: sum(n for other, n in gaps.items() if abs(other - gap) <= 2) for gap in gaps}  # Safari rounds: 424 and 423
        down = max(near, key=lambda gap: (near[gap], gaps[gap]))
        if near[down] < 2 and len(gaps) > 1 or down < 0:  # one is enough when nothing says otherwise: a long text, then one choice
            return []
        for el in later:
            same = next((o for o in known.get(key(el), ()) if min(abs(o["y"] - el["y"]), abs(o["y"] - el["y"] - down)) <= 3), None)
            if same is None:
                out.append({**el, "y": el["y"] + down})
            elif abs(same["y"] - el["y"] - down) <= 3:
                same["h"] = max(same["h"], el["h"])  # it was cut off at the bottom
    return out


def plain_question(controls: list[dict], area: tuple[int, int, int, int], texts: list[str] = ()) -> str:
    """The question in the page's own words, "" unless it is certain that nothing is missing from them.

    23 December: the 4B copied "What is the chance that it is blue?" as "red" from the screenshot, and left out three
    of four readings; the page had both word for word, and a copy takes it 8 to 13 s. But a page says nothing of a
    formula that is drawn, and tells a power or a fraction in pieces ("x", "2"). So it has to look like plain writing:
    a heading with a number, whole sentences below each other without a gap, then A, B, C in a column, each with one
    text beside it, and no picture between them. Anything else is copied from the screenshot.
    `texts` is all text of the page: a control's own is cut after 120 characters."""

    def within(el, box) -> bool:
        x, y = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
        return box[0] <= x < box[0] + box[2] and box[1] <= y < box[1] + box[3]

    placed = [el for el in controls if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) and within(el, area)]
    links = [el for el in placed if el.get("role") == "AXLink"]
    says = []
    for el in placed:
        said = " ".join(str(el.get("value") or el.get("title") or "").split())
        if el.get("role") != "AXStaticText" or not said or any(within(el, (a["x"], a["y"], a["w"], a["h"])) for a in links):
            continue
        if len(said) >= 100:
            whole = [t for t in (" ".join(t.split()) for t in texts) if t.startswith(said)]
            if len(whole) != 1 and len({*whole}) != 1:
                return ""
            said = whole[0]
        says.append((el["y"], el["x"], el, said))
    says.sort(key=lambda t: t[:2])
    own = " ".join(" ".join(t.split()) for t in texts)
    if any(_NUMBER_HEAD.fullmatch(t[3]) and t[3] in own for t in says):
        # What the page does not say is the browser's: Zen's sidebar has each tab's title and site beside the question.
        # Only what stands wholly beside the page's own words goes: a line among them that the page does not say is a doubt.
        # From the heading down: above it the text of a window can begin with the name of Zen's workspace.
        top = min(t[0] for t in says if _NUMBER_HEAD.fullmatch(t[3]) and t[3] in own)
        page = [el for y, _, el, said in says if y >= top and said in own]
        left, right = min(el["x"] for el in page), max(el["x"] + el["w"] for el in page)
        for y, x, el, said in says:  # right at the end of one of its lines it is a part of that: a formula that the page's text leaves out
            if said not in own and any(abs(y - o["y"]) < 14 and -4 <= max(x - o["x"] - o["w"], o["x"] - x - el["w"]) < 24 for o in page):
                return ""
        says = [t for t in says if t[3] in own or left < t[2]["x"] + t[2]["w"] and t[2]["x"] < right]
    heads = [i for i, (*_, said) in enumerate(says) if _NUMBER_HEAD.fullmatch(said)]
    if len(heads) != 1:
        return ""
    says = says[heads[0] :]
    head = says.pop(0)[2]
    labels: list[int] = []
    for i, (_, _, _, said) in enumerate(says):
        m = _A_LABEL.fullmatch(said)
        if m and m[1] == chr(ord("A") + len(labels)):
            labels.append(i)
    if not labels and (named := _named_choices([el for el in placed if el["y"] > head["y"]])):
        first, last = named[0][0], named[-1][0]
        stem, choices = [t for t in says if t[0] < first["y"]], [said for _, said in named]
        if any(first["y"] <= t[0] < last["y"] + last["h"] for t in says):
            return ""  # something beside the choices that is not in their names
    elif len(labels) < 2:
        return ""
    else:
        stem, choices = says[: labels[0]], []
        first, last = says[labels[0]][2], says[labels[-1]][2]
    # (A tab with a question for its title stands in another column than the question.)
    if not stem or any(abs(says[i][1] - first["x"]) > 14 for i in labels) or max(t[1] for t in stem) - min(t[1] for t in stem) > 14:
        return ""
    for i, end in zip(labels, [*labels[1:], len(says)], strict=False):
        label, middle = says[i][2], says[i][0] + says[i][2]["h"] / 2
        beside = [t for t in says[i + 1 : end] if t[1] > label["x"]]
        beside = [t for t in beside if t[0] - 6 <= middle <= t[0] + t[2]["h"] + 6] if i == labels[-1] else beside
        if len(beside) != 1 or not (beside[0][0] - 6 <= middle <= beside[0][0] + beside[0][2]["h"] + 6):
            return ""
        choices.append(beside[0][3])
    # The name of the exam may stand under the heading, as a link.
    below = max([head["y"] + head["h"], *(a["y"] + a["h"] for a in links if head["y"] < a["y"] and a["y"] + a["h"] <= stem[0][0])])
    for y, _, el, said in stem:
        if y - below > 34 or y < below - 4 or len(said) < 8 or re.search(r"[A-Za-z]\d", said) or not re.match(r"[\"“'(]?[A-Z0-9]", said) or not re.search(r"[.?!:][\"”')]*$", said):
            return ""  # a gap where a formula or a picture is, two texts in one line, x2 for a power, or half a sentence
        below = y + el["h"]
    if first["y"] - below > 44:
        return ""
    box = (area[0], head["y"], area[2], last["y"] + last["h"] - head["y"])
    if any(el.get("role") not in ("AXStaticText", "AXRadioButton", "AXButton", "AXLink", "AXCheckBox", "AXCell", "AXRow") and within(el, box) for el in placed):
        return ""  # a picture, a field, a table: something that is not said here
    text = " ".join(said for *_, said in stem) + "".join(f" {chr(65 + i)}) {c}" for i, c in enumerate(choices))
    return "" if needs_picture(text) or len(text) > 1500 else text


_ON_SCREEN = re.compile(
    r"\b(?:problem|question|exercise)s?\b.{0,40}?\b(?:on|at|in) (?:the |my )?(?:(?:left|right|top|bottom)(?:[- ]hand)?(?: side)?|screen|page|window|tab|display)\b",
    re.I,
)
_WRITTEN_OUT = re.compile(r"[=+^∫√]|\d\s*[*/x-]\s*\d|:\s*\S+(?:\s+\S+){3,}|\bintegral of\b|\bderivative of\b", re.I)


def on_screen(task: str) -> bool:
    """ "Solve the question on the left side of my screen": one problem to
    read there and to answer in words, not one that the request itself has."""
    task = _meant(task)
    if _not_asked(task):
        return False
    if only_tells(task):
        said = _NO_CLICKS.sub(" ", task)
        return re.search(r"\b(?:questions?|problems?|exercises?|quiz|test|homework|answers?)\b", said, re.I) is not None and not relay_to(task) and not _WRITTEN_OUT.search(said)
    if _THIS_ONE.search(task) and re.search(r"\b(?:explain\w*|walk me through|help me understand|(?:don'?t|do not) (?:get|understand)|break (?:it |this )?\w* ?down)\b", task, re.I) and not any(rx.search(task) for rx in (_PICKS_IT, _SUBMIT, _ALL, _SOME, _NEXT)):
        return not relay_to(task) and not _WRITTEN_OUT.search(task)  # "I don't get this question", "explain this problem to me"
    return bool(
        (_ON_SCREEN.search(task) or _THIS_ONE.search(task)) and re.search(r"\b(?:solve|answer|do|work out|figure out|what)\b", task, re.I)
        and not relay_to(task) and not _WRITTEN_OUT.search(task)
        and not any(rx.search(task) for rx in (_PICKS_IT, _SUBMIT, _ALL, _SOME, _NEXT))
    )  # fmt: skip


SHOWN_PROMPT = """Below is a problem written out as text from the user's screen (the user is practising); a figure is described in words. The user said: "{task}"
Solve the problem. Work it out step by step and check the result, against the choices if there are any.
Only if the text stops in the middle of the problem, or a lettered choice is plainly missing (the screen was cut off), reply only: MORE
A figure is described by eye, so its values may be a little off: if no choice fits exactly, pick the one that fits best.

{text}

Otherwise reply with exactly these two lines, maths in plain text without LaTeX:
ANSWER: <the answer; with choices, the letter of the right one and what it says>
WHY: <the solution in one to three short sentences; every step, if the user asked for steps or an explanation>"""


async def solve_shown(solver, shots: list[Frame], task: str, seconds: float = 240.0, tokens: int = 6000) -> str:
    """What to show the user for the problem on the screen, solved by a model
    that reads no pictures (brain/described.py): "MORE" when part of it is
    off the screen, "" without an answer."""
    import asyncio

    from ..types import Message
    from .described import PROBLEM_PROMPT

    said = ""
    try:
        async with asyncio.timeout(seconds):
            text = await solver.text_of(shots, PROBLEM_PROMPT)
            if not text:
                return ""
            prompt = SHOWN_PROMPT.format(task=" ".join(task.replace('"', "'").split())[:500], text=text)
            async for chunk in solver.stream([Message("user", prompt)], max_tokens=tokens):
                said += chunk
    except Exception:  # also out of time: what it wrote may do
        pass
    plain = said.replace("**", "")
    found = re.findall(r"^\s*ANSWER:\s*(.+?)\s*(?=^\s*WHY:|\Z)", plain, re.M | re.S)
    if not found:
        return "MORE" if re.search(r"^\s*MORE\b", plain, re.M) else ""
    why = re.findall(r"^\s*WHY:\s*(.+)", plain, re.M | re.S)
    return " ".join(found[-1].split())[:300] + (f"\n{why[-1].strip()[:1500]}" if why else "")


COPY_PROBLEM_PROMPT = """The user said: "{task}"
Copy the problem or question on this screenshot that they mean, with its answer choices if it has any, exactly as printed. If there is an AI chat beside it, copy nothing from the chat. Write maths in plain text: fractions as (top)/(bottom), powers as x^3, square roots as sqrt(x), limits as lim x->inf. Read every sign and power exactly. For a choice that is a graph or a picture, write [picture]. Reply in one line with only the problem, and its choices like this: A) <choice> B) <choice> ... If there is no problem on it, reply none."""


async def copy_problem(provider, frame: Frame, task: str, seconds: float = 120.0) -> str:
    """As copy_question, for one problem that may have no choices."""
    prompt = COPY_PROBLEM_PROMPT.format(task=" ".join(task.replace('"', "'").split())[:300])
    said = clean_copy(" ".join((await _ask(provider, prompt, frame, 500, seconds)).split()).strip("\"'` "))
    return "" if len(said) < 5 or said.lower().startswith("none") else said[:1500]


def has_choices(text: str) -> bool:
    return bool(re.search(r"(?<![\w(])A\)", text))


def tell_line(task: str, choices: bool) -> str:
    """What to ask the chat for when its answer goes into the bubble."""
    form = (
        "Final answer: <the letter of the right choice>"
        if choices
        else "Final answer: <the answer, in plain text without LaTeX>"
    )
    if re.search(
        r"\b(?:explain\w*|explanation|steps?|step-by-step|show (?:the |your |its )?work|how|why)\b", task, re.I
    ):
        return f" Solve it and explain it in short. End your reply with this line: {form}"
    return f" Solve it. Reply with only this line and nothing else: {form}"


_FINAL_LINE = re.compile(r"\bfinal answer\s*(?:is\s*)?[:\-]?[\s*]*", re.I)
_NOT_ANSWER = re.compile(
    r"\b(?:gemini|chatgpt|claude|copilot|grok|deepseek|perplexity)\b|can make mistakes|^\s*(?:share|copy|sources?|you said)\b",
    re.I,
)


def told(texts: list[str], asked: str) -> str:
    """What the chat's last "Final answer:" line says, from its window's text.
    A formula may be texts of its own after it: "Final answer: x =", "3"."""
    key = " ".join(asked.split())[:40]
    start = max((i for i, t in enumerate(texts) if key and key in " ".join(t.split())), default=-1)
    after = texts[start + 1 :]
    for i in range(len(after) - 1, -1, -1):
        found = list(_FINAL_LINE.finditer(after[i]))
        if not found:
            continue
        said = after[i][found[-1].end() :].strip()
        for more in after[i + 1 : i + 12]:
            if said and not re.search(r"[=+\-*/(,^<>≤≥≈]$", said) or _NOT_ANSWER.search(more):
                break
            said = f"{said} {more.strip()}".strip()
        said = " ".join(said.replace("**", "").split()).strip("`$ ")
        return "" if said.startswith("<the ") else said[:200]
    return ""


def shown_answer(e: Exam) -> str:
    """The bubble: "Gemini's answer: B) 14"."""
    said = e.letter
    if has_choices(e.copied) and (m := re.match(r"\(?([A-J])\b\)?", said)):
        said = m[1]
        body = re.search(rf"(?<![\w(]){said}\)\s*(.+?)(?=\s+{chr(ord(said) + 1)}\)|$)", e.copied)
        if body and "[picture" not in body[1].lower():
            said += f") {body[1].strip()}"
    return f"{e.via}'s answer: {said}"


def clean_copy(said: str) -> str:
    """What is left of the reply's form: "the question> ...", "</the question>",
    "Question 2 Spring 2017 Exam 1> ..." and "... is> A) ..." (21 December)."""
    said = re.sub(r"<\s*/?\s*the question\s*>|</\s*question\s*>", " ", said, flags=re.I)
    said = re.sub(r"^\s*the question\s*>\s*", "", said, flags=re.I)
    said = re.sub(r"^((?:question|problem|exercise)\b[^<>:=\-]{0,60}?)\s*>\s*", r"\1: ", said, flags=re.I)
    said = re.sub(
        r"([^\s\-=<>])>(\s+\(?A[).:])", r"\1\2", said
    )  # glued to the word before choice A: not "x > 0", not "->"
    if "<" not in re.split(r"\s\(?[A-J][).:]\s", said)[-1]:
        said = re.sub(r"(?<=[^\s\-=])>\s*$", "", said)  # the form's last ">", not the end of a vector <1, 2>
    return " ".join(said.split())


def chat_reply(texts: list[str], asked: str) -> str:
    """The chat window's text after the question typed into it."""
    key = " ".join(asked.split())[:40]
    start = max((i for i, t in enumerate(texts) if key and key in " ".join(t.split())), default=-1)
    return " ".join(texts[start + 1 :] if start >= 0 else texts)


def chat_answer(texts: list[str], asked: str, final: bool = False) -> str:
    """The letter the chat gave, from the window's text after the question
    typed into it: its last "Final answer"; else, unless `final`, its last
    "Answer: C" or "the answer is C" (a chat that kept no form)."""
    after = chat_reply(texts, asked)
    found = [m[1].upper() for m in _FINAL.finditer(after)]
    if not found and not final:
        found = [m[1].upper() for m in _ANSWER.finditer(after) if m[0] not in asked]
    return found[-1] if found else ""


ANSWER_PROMPT = """The screenshot shows an AI chat that was asked a question with answer choices. Has it finished its reply, ending with a line "Final answer: <letter>"? If so, reply with only that letter. Reply none if it is still writing or thinking, or gave no final answer."""


TOLD_PROMPT = """The screenshot shows an AI chat that was asked to solve a problem. Has it finished its reply, with a line "Final answer: ..."? If so, reply with only what its last such line says after the colon. Reply none if it is still writing or thinking, or gave no final answer."""


async def told_in_picture(provider, frame: Frame) -> str:
    said = (await _ask(provider, TOLD_PROMPT, frame, 80)).strip(" \"'*`")
    said = _FINAL_LINE.sub("", said, count=1)
    return "" if not said or said.lower().startswith("none") or "<the " in said else said[:200]


async def answer_in_picture(provider, frame: Frame) -> str:
    said = (await _ask(provider, ANSWER_PROMPT, frame, 6)).strip(" .\"'*()")
    return said.upper() if re.fullmatch(r"[A-Ja-j]", said) else ""
