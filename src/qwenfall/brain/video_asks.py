"""Questions about the YouTube video that is open: a summary, "what does he say
about ...", "skip to the part where ...".

20 December: asked to summarize a video, the 4B wrote down what it saw in one
picture of it. Gemini has the whole video behind YouTube's own Ask button, so
it is asked first; without that button the transcript goes to the model on this
Mac. The steps on the page are in steps.py (`_about_video`); here is what the
user wants, and what the page's text says.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

from .. import wordings
from ..instant import _PLEASE_SUFFIX, _POLITE
from ..types import Frame
from .look import _ask, _or_nothing
from .prompt import _OLD_NOTE, _WRITES

TO_GEMINI = "summarize video in a concise way"  # the owner's words
PART_CHARS = 9000  # about 2300 tokens: fits a small model's context with room to answer
PARTS = 10  # about an hour and a half of talking; of a longer video, parts spread over all of it
PART_TIMEOUT_S = 45.0

_SUM = (
    r"(?:summari[sz]e|summary|sum\s+(?:(?:it|this|that|(?:the|this)\s+video)\s+)?up|recap|tl;?\s?dr|gist|takeaways?"
    r"|(?:key|main)\s+(?:points?|ideas?|takeaways?))"
)
_SUMS = re.compile(rf"\b{_SUM}\b", re.I)
_THIS_VIDEO = re.compile(
    r"\b(?:this|the|that|his|her|their|my|current)\s+(?:\w+\s+){0,2}?(?:video|clip|vid|podcast|episode|lecture|talk|interview|stream)\b",
    re.I,
)
# Something else is meant.
_OTHER = re.compile(
    r"\b(?:page|article|website|site|e-?mails?|pdf|documents?|docs?|files?|folders?|chat|conversation|messages?|comments?|book|paper|screen|selection|selected)\b",
    re.I,
)
_FINDS = re.compile(
    r"\b(?:find|search|look\s+(?:up|for)|pull\s+up|bring\s+up|open|play|watch|put\s+on|show\s+me)\b", re.I
)
_THEN_SUMS = re.compile(
    rf"(?:\band\b|\bthen\b|[,.;])\s*(?:(?:then|and|please|can you|could you|also)\s+)*(?:(?:give|tell|write|make|get|show)\s+(?:me\s+)?)?(?:(?:a|an|the|it)\s+)?(?:\w+\s+)?{_SUM}\b",
    re.I,
)
_WHO = r"(?:he|she|they|it|the\s+(?:guy|man|woman|person|speaker|host|narrator|teacher|creator|youtuber|video))"
_SAID = re.compile(
    rf"\b(?:what|when|where|why|how|who|does|did|do)\b.{{0,40}}?\b{_WHO}\b\s+(?:\w+\s+){{0,2}}?(?:say|says|said|mention|mentions|mentioned|talk|talks|talking|explain|explains|explained|recommend|recommends|think|thinks)\b",
    re.I,
)
_QUESTION = re.compile(
    r"^(?:what|what's|whats|when|where|why|how|who|who's|which|is|are|was|were|does|do|did|tell\s+me|explain|describe|find\s+out)\b",
    re.I,
)
_ABOUT = re.compile(r"^what(?:'s|s|\s+is)\s+(?:this|it)(?:\s+(?:video|one))?\s+(?:all\s+)?about$", re.I)
_PART = re.compile(
    r"^(?:skip|jump|go|seek|scrub|fast[\s-]?forward|rewind|find|(?:take|bring)\s+(?:me|it|us)|show\s+me|play)\s+(?:(?:ahead|forwards?|back|me)\s+)?(?:to\s+)?(?:the\s+)?"
    r"(?:(?:part|bit|section|moment|point|place|scene|chapter|spot)\s+(?P<what>(?:where|when|about|with|on|in\s+which|that|of)\b.+)|(?P<bare>(?:where|when)\b.+))$",
    re.I,
)  # 20 December: "skip to where Mr. Beast talks about the cameras" has no "part"
# "Skip to what he is sorry about" (21 December, 22:10: the 4B only scrolled). Not "go to what ...", nor "skip to what's next".
_PART_WHAT = re.compile(
    r"^(?:skip|jump|seek|scrub|fast[\s-]?forward|rewind)\s+(?:(?:ahead|forwards?|back|me)\s+)?to\s+(?P<what>(?:what|why|how|who)\b(?!(?:'s|\s+is|\s+comes)\s+(?:next|new|after)\b).+)$",
    re.I,
)
_BARE_SUM = re.compile(
    rf"^(?:(?:give|tell|write|make|get)\s+(?:me\s+)?)?(?:(?:a|an|the)\s+)?(?:\w+\s+)?{_SUM}(?:\s+(?:of\s+)?(?:it|this|that|everything|all\s+of\s+(?:it|this)|for\s+me))*$",
    re.I,
)
# "On the YouTube video on my screen, how much ...": the screen is where the video is.
_ON_SCREEN = re.compile(r"\s*,?\s*\b(?:on|in)\s+(?:my|the|this)\s+screen(?:\s+(?:right\s+)?now)?\b\s*,?", re.I)
_IN_VIDEO = re.compile(
    r"^(?:(?:on|in|about|from|for)\s+(?:the|this|that)\s+(?:youtube\s+)?(?:video|clip|vid)(?:\s+(?:that's|that\s+is|i'm|i\s+am)\s+(?:open|playing|watching))?)\s*[,:]?\s+",
    re.I,
)
# Somebody in the video, or the thing it is about: "how much did he buy the camera for?"
# Asked while a video is open (steps.py), that is a question about the video.
_PERSON = re.compile(
    r"\b(?:he|she|they|him|his|her|hers|them|their|he's|she's|they're|the\s+(?:guy|man|woman|person|speaker|host|narrator|creator|youtuber))\b",
    re.I,
)
_LEAD = re.compile(r"^(?:find\s+out|let\s+me\s+know)\s+", re.I)
_INTO_NOTE = re.compile(r"[\s,.]*\b(?:and|then)\b(?:(?!\b(?:and|then)\b).)*\bnotes?\b.*$", re.I | re.S)


# "... and send it to Nora". The steps for a video write to nobody, so they have to say so (23 December: the summary
# came, and of the sending not a word).
_TO_WHOM = r"(?P<who>(?!(?:me|myself|us|my\s+notes?|(?:the|a)\s+notes?)\b)(?:(?:my|our|the|his|her|their)\s+(?:\w+\s+)?)?[^\W\d_][\w'-]*(?:\s+(?-i:[A-Z])[\w'-]*)*)"
_SEND = r"(?:send|text|message|forward|share|post|e-?mail|dm|i?message|whats ?app)"
_THE_SUM = rf"(?:(?:a|an|the|your)\s+)?(?:(?:short|quick|brief|little)\s+)?(?:it|that|this|them|answer|result|{_SUM})\b"
_SENDS = (
    re.compile(rf"(?:[\s,;.]+(?:and|then)\b)+\s*(?:(?:also|please|then)\s+)*{_SEND}\s+{_THE_SUM}.*?\s(?:to|with|on|in)\s+{_TO_WHOM}.*$", re.I | re.S),
    re.compile(rf"(?:[\s,;.]+(?:and|then)\b)+\s*(?:(?:also|please|then)\s+)*(?:{_SEND}|tell)\s+(?=(?:my\s|(?-i:[A-Z]))){_TO_WHOM}(?:\s+(?:about\s+)?{_THE_SUM})?\W*$", re.I),
)
_SENDS_FIRST = (
    re.compile(rf"^(?:{_SEND}|give)\s+(?=(?:my\s|(?-i:[A-Z]))){_TO_WHOM}\s+(?:a|an|the)\s+(?:\w+\s+)?{_SUM}\b", re.I),
    re.compile(rf"^{_SEND}\s+(?:(?:a|an|the)\s+)?(?:\w+\s+)?{_SUM}\b.*\s(?:to|with)\s+{_TO_WHOM}\W*$", re.I),
)


def sends_to(task: str) -> tuple[str, str]:
    """Who is to get the answer about a video, and the request without that. "" for nobody but the user."""
    said = " ".join(task.replace("\u2019", "'").split())
    for rx in (*_SENDS, *_SENDS_FIRST):
        if m := rx.search(said):
            who = re.sub(r"^(?:my|our)\b", "your", m["who"], flags=re.I)
            return who, said[: m.start()] if rx in _SENDS else said
    return "", said


@dataclass
class VideoAsk:
    kind: str  # summary | question | moment
    question: str  # as Gemini gets it
    note: bool = False
    after: bool = False  # the video has to be found and opened first
    loose: bool = False  # only about the video if one is open: "how much did he pay?"
    stage: str = "start"
    screens: int = 0
    presses: int = 0  # of the Ask button
    shuts: bool = False  # the last of them closed a panel that was open
    opened: bool = False  # the description is unfolded
    tab: bool = False  # the panel's Transcript tab was pressed
    again: bool = False  # "Show transcript" was pressed a second time
    asked: bool = False  # Gemini got the question
    before: list[str] = field(default_factory=list)  # the page's text before it
    buttons: list[str] = field(default_factory=list)  # ... and its buttons
    ask_y: int = 0  # how far down Ask was, in thousandths of the screen
    down: int = 0  # scrolled down to the panel
    downs: int = 0  # ... in so many scrolls
    moved: bool = False  # the page was scrolled on the way to the transcript
    said: list = field(default_factory=list)  # the transcript, once it is read
    ups: int = 0  # scrolls back to the player
    sends: str = ""  # who was to get it as well: that is not done, and said

    def unsent(self) -> str:
        return f" I did not send it to {self.sends}." if self.sends else ""


def video_ask(task: str) -> VideoAsk | None:
    """What `task` wants to know about a video. Whether one is open is for the
    page to say: "summarize this" can be about anything."""
    who, rest = sends_to(task)
    found = _video_ask(rest)
    if not found and (plain := wordings.video_words(rest)):  # in words that these rules do not know
        found = _video_ask(plain)
    if found and found.kind == "moment" and who:
        return _video_ask(task) or _video_ask(wordings.video_words(task) or "")  # "skip to the part where he packs it and sends it to Nora"
    if found:
        found.sends = who
    return found


def _video_ask(task: str) -> VideoAsk | None:
    said = " ".join(task.replace("\u2019", "'").split())
    note = bool(_WRITES.search(said) and not _OLD_NOTE.search(said))
    text = _PLEASE_SUFFIX.sub("", _POLITE.sub("", said).rstrip(" .,!?")).strip(" .,!?")
    text = re.sub(r"^(?:and|then|now|so|ok|okay|also|uh|um)[\s,]+", "", text, flags=re.I)
    text = re.sub(r"^(?:(?:can|could|would|will) you|please|go ahead and)\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:(?:uh|um|uhm|er)[\s,]+)+", "", text, flags=re.I)  # "can you uh skip to ..."
    asks = _INTO_NOTE.sub("", text).strip(" .,!?") if note else text
    asks = _ON_SCREEN.sub(" ", asks).strip(" .,!?")
    this = False
    if m := _IN_VIDEO.match(asks):
        asks, this = asks[m.end() :].strip(" .,!?"), True
    if re.fullmatch(r"what(?:'s| is| was) (?:his|her|their) (?:newest|latest|last|most recent|first|oldest) (?:youtube )?(?:video|vid|upload)", asks, re.I):
        return None  # to be found, not a question about the one that is open
    if not asks or len(asks) > 400:
        return None
    if (m := _PART.match(asks)) and not (m["bare"] and _OTHER.search(m["bare"])):  # not "go to where the comments are"
        what = (m["what"] or m["bare"]).strip()
        if re.match(r"(?:of|on|in)\s+(?:the|this|that|my)\s+(?:\w+\s+)?(?:page|article|website|site|e-?mail|pdf|document|doc|file|chat|conversation|book|paper)\b", what, re.I):
            return None  # "go to the part of the page about shipping"
        if re.fullmatch(r"(?:where\s+)?(?:the\s+)?comments?(?:\s+section)?(?:\s+(?:are|is|start|begin)s?)?", what, re.I):
            return None  # that is a place on the page
        return VideoAsk("moment", f"At what time in the video is the part {what}? Reply with only the timestamp.")
    if (m := _PART_WHAT.match(asks)) and not _OTHER.search(m["what"]):
        return VideoAsk(
            "moment", f"At what time in the video is the part about {m['what'].strip()}? Reply with only the timestamp."
        )
    if _OTHER.search(asks):
        return None
    this = this or bool(_THIS_VIDEO.search(asks))
    if s := _SUMS.search(asks):
        if f := _FINDS.search(asks[: s.start()]):
            # "Find a video about a summary of the Odyssey" asks for no summary.
            then = _THEN_SUMS.search(asks, f.end())
            found = re.search(r"\b(?:videos?|youtube|vids?)\b", asks, re.I)
            return VideoAsk("summary", TO_GEMINI, note, after=True) if then and found else None
        return VideoAsk("summary", TO_GEMINI, note) if this or _BARE_SUM.match(asks) else None
    if _ABOUT.match(asks) or _QUESTION.match(asks) and (this or _SAID.search(asks)):
        return VideoAsk("question", _asked(asks), note)
    if _QUESTION.match(asks) and _PERSON.search(asks) and not re.search(r"\b(?:last\s+night|yesterday|today|tonight|this\s+(?:morning|week|weekend|season|year)|tomorrow)\b", asks, re.I):
        return VideoAsk("question", _asked(asks), note, loose=True)
    return None


def _asked(asks: str) -> str:
    asks = _LEAD.sub("", asks) or asks
    return f"{asks[0].upper()}{asks[1:]}? Answer in a concise way."


# ---------------------------------------------------------------- the page's text
_STAMP = re.compile(r"^(\d{1,2}(?::\d{2}){1,2})$")
_STAMPED = re.compile(r"^(\d{1,2}(?::\d{2}){1,2})\s+(\S.*)$", re.S)
# How a line of the transcript is named for a screen reader: "1 minute, 5 seconds and then we ...".
_SPOKEN = re.compile(r"^(?:(\d+)\s+hours?,?\s*)?(?:(\d+)\s+minutes?,?\s*)?(?:(\d+)\s+seconds?,?\s*)?(\S.*)?$", re.S)


# "5 hours ago" beside a comment. 21 December, 21:43: four comments under a video were read as its
# transcript ("0:00 to 300:00, 4 lines"), and the summary was of the pinned comment.
_AGO = re.compile(r"\W*\d+\s+(?:second|minute|hour)s?\s+ago\b(?:\W*edited\W*)?", re.I)


def stamp(text: str) -> int:
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(part)
    return total


def _timed(texts: list[str]) -> list[tuple[int, str]]:
    """Each line with a time, and the words up to the next time."""
    out: list[tuple[int, list[str]]] = []
    for text in (" ".join(t.split()) for t in texts):
        if _AGO.fullmatch(text):
            if out:
                out[-1][1].extend([""] * 4)  # what follows is a comment
            continue
        if m := _STAMP.match(text):
            out.append((stamp(m[1]), []))
        elif m := _STAMPED.match(text):
            out.append((stamp(m[1]), [m[2]]))
        elif (m := _SPOKEN.match(text)) and any(m.group(1, 2, 3)):
            out.append((int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0), [m[4]] if m[4] else []))
        elif out and len(out[-1][1]) < 4:
            out[-1][1].append(text)
    return [(t, " ".join(filter(None, words))) for t, words in out]


def transcript(*lists: list[str]) -> list[tuple[int, str]]:
    """The transcript on the page, as (seconds, words); [] without one. Other
    things have times too: the lengths of the videos at the side go up and
    down, and chapters are far apart."""
    best: list[tuple[int, str]] = []
    for texts in lists:
        run: list[tuple[int, str]] = []
        for t, words in [*_timed(texts), (-1, "")]:
            if run and t < run[-1][0]:
                spoken = [r for r in run if r[1]]
                # The length of the first video at the side can follow the last line.
                tail = range(max(1, len(spoken) - 6), len(spoken))
                spoken = spoken[: next((i for i in tail if spoken[i][0] - spoken[i - 1][0] > 120), len(spoken))]
                gaps = [b[0] - a[0] for a, b in zip(spoken, spoken[1:], strict=False)]
                if (
                    len(spoken) >= 4
                    and median(gaps) <= 25
                    and sum(len(w) for _, w in spoken) > sum(len(w) for _, w in best)
                ):
                    best = spoken
                run = []
            run.append((t, words))
    return best


_FOOT = re.compile(
    r"^\W*(?:ask (?:a question|anything|about|gemini|youtube)\b.*|.*\bcan make mistakes\b.*|.*\b(?:quality|accuracy) may vary\b.*|.*\bexperiment(?:al)?\b.*"
    r"|(?:good|bad) response|copy(?: (?:text|response))?|learn more|share feedback|send(?: feedback)?|report.*)\W*$",
    re.I,
)
_BUSY = re.compile(r"^\W*(?:thinking|generating|loading|analy[sz]ing|searching|working)\b.{0,40}$", re.I)


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def gemini_answer(texts: list[str], question: str, before: list[str]) -> str:
    """What the page says under the question and did not say before it was asked."""
    asked = _plain(question)
    # The panel may show the question cut short, or in other letters: 20 December, a long one was not found.
    at = max(
        (
            i
            for i, t in enumerate(texts)
            if (p := _plain(t)) == asked or len(p) >= 24 and (asked.startswith(p) or p.startswith(asked[:60]))
        ),
        default=-1,
    )
    if at < 0:
        return ""
    old, out, known = set(before), [], 0
    for text in (" ".join(t.split()) for t in texts[at + 1 :]):
        if not text or _BUSY.match(text):
            continue
        if _FOOT.match(text):
            if out:
                break
            continue
        if text in old and len(text) > 2:
            known += 1
            if out and known >= 3:
                break  # the rest of the page
            continue
        known = 0
        out.append(text)
        if sum(map(len, out)) > 3000:
            break
    said = re.sub(r"\s+([,.;:!?)])", r"\1", " ".join("\n- " + t.lstrip("•- ") if t.startswith("•") else t for t in out))
    # Gemini's times are buttons, not text: "(0:12 - 1:40)" reads "( -)".
    said = re.sub(r"\s*\((?:[\s,;\-\u2013\u2014]|and|to)*\)", "", said)
    return re.sub(r" ?\n ?", "\n", said).strip()


def new_times(buttons: list[str], before: list[str]) -> list[str]:
    """The times that came as buttons with the answer, in order: Gemini's
    "1:14" is a button that jumps there, so it is not in the page's text."""
    old, out = Counter(before), []
    for name in buttons:
        name = " ".join(name.split())
        if old[name] > 0:
            old[name] -= 1
        elif len(name) <= 40 and first_time(name) is not None:
            out.append(name)
    return out


def short(text: str, limit: int) -> str:
    """Cut at the end of a sentence."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("\n"), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1].rstrip() if end > limit // 2 else cut.rsplit(" ", 1)[0] + " ..."


def first_time(text: str) -> int | None:
    m = re.search(r"(?<![\d:])\d{1,2}(?::\d{2}){1,2}(?![\d:])", text)
    return stamp(m[0]) if m else None


# --------------------------------------------------- the transcript, on this Mac
SUMMARY_PROMPT = """This is the transcript of a YouTube video:
<transcript>
{text}
</transcript>
Summarize the video in a concise way: first one sentence that says what it is about, then at most five short lines that begin with "- ", with the main points in order. Use only what is said there. Reply with only the summary."""
PART_PROMPT = """This is part {n} of {of} of the transcript of a YouTube video:
<transcript>
{text}
</transcript>
{want} Use only what is said there. Reply with only that, in at most four short sentences. If this part has nothing for it, reply none."""
MERGE_PROMPT = """These are notes on the parts of one YouTube video, in order:
{text}

{want} Use only these notes. Reply with only that."""
QUESTION_PROMPT = """This is the transcript of a YouTube video:
<transcript>
{text}
</transcript>
{want} Use only what is said there. Reply with only the answer, in one to three sentences. If it is not said there, reply none."""
# Asked to write down "what there is for it", the 4B made up headphones that nobody had mentioned (20 December, a test).
PART_QUESTION_PROMPT = """This is part of the transcript of a YouTube video:
<transcript>
{text}
</transcript>
Question about the video: {want}
Is the thing the question asks about named in this part? If it is not, reply with only: none. If it is, reply with only what is said about it, in one or two sentences, with the exact names and numbers."""
MOMENT_PROMPT = """These are lines of the transcript of a YouTube video, each with its time:
{text}

{want} If it is in these lines, reply with only the time of the line where it begins. If it is not, reply none."""
_SUM_UP = 'Summarize the video in a concise way: first one sentence that says what it is about, then at most five short lines that begin with "- ", with the main points in order.'


def parts_of(lines: list[str]) -> list[str]:
    out = [""]
    for line in lines:
        if out[-1] and len(out[-1]) + len(line) > PART_CHARS:
            out.append("")
        out[-1] += line
    return out


async def from_transcript(provider, said: list[tuple[int, str]], ask: VideoAsk, stopping=lambda: False) -> str:
    """The answer of the model on this Mac, "" when the transcript has none."""
    if ask.kind == "moment":
        for part in parts_of([f"{t // 60}:{t % 60:02} {w}\n" for t, w in said]):
            if stopping():
                return ""
            reply = _or_nothing(
                await _ask(provider, MOMENT_PROMPT.format(text=part, want=ask.question), None, 16, PART_TIMEOUT_S), 40
            )
            at = first_time(reply)
            if at is not None and f"{at // 60}:{at % 60:02} " in part:  # a line it was shown
                return f"{at // 60}:{at % 60:02}"
        return ""
    parts = parts_of([w + " " for _, w in said])
    some = len(parts) > PARTS
    if some:
        parts = [parts[round(i * (len(parts) - 1) / (PARTS - 1))] for i in range(PARTS)]
    want = _SUM_UP if ask.kind == "summary" else f"The user asks about the video: {ask.question}"
    if len(parts) == 1:
        prompt = SUMMARY_PROMPT if ask.kind == "summary" else QUESTION_PROMPT
        return _or_nothing(
            await _ask(provider, prompt.format(text=parts[0], want=want), None, 320, PART_TIMEOUT_S, lines=True), 1600
        )
    notes = []
    asked = ask.question.removesuffix(" Answer in a concise way.")
    for n, part in enumerate(parts, 1):
        if stopping():
            return ""
        if ask.kind == "summary":
            prompt = PART_PROMPT.format(n=n, of=len(parts), text=part, want="Write down what is said in this part.")
        else:
            prompt = PART_QUESTION_PROMPT.format(text=part, want=asked)
        if note := _or_nothing(await _ask(provider, prompt, None, 160, PART_TIMEOUT_S), 900):
            notes.append(f"{len(notes) + 1}. {note}")
    if not notes:
        return ""
    reply = _or_nothing(
        await _ask(
            provider, MERGE_PROMPT.format(text="\n".join(notes), want=want), None, 320, PART_TIMEOUT_S, lines=True
        ),
        1600,
    )
    return f"{reply}\n(From parts of a very long video.)" if reply and some else reply


GEMINI_PROMPT = """The screenshot shows a YouTube page with a panel where the user asked about the video: "{question}" Copy the answer under that question, word for word. Reply with only the answer. If there is no answer yet, reply none."""


async def read_answer(provider, frame: Frame, question: str) -> str:
    """The answer in the panel as the model sees it, when the app cannot read the page."""
    return _or_nothing(
        await _ask(provider, GEMINI_PROMPT.format(question=question), frame, 400, 25.0, lines=True), 1600
    )
