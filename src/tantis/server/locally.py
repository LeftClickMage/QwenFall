""" "Use local AI. Who is the president of the United States?": answered by a model on this Mac (brain/local_asks.py reads it).

The owner's rule, 28 December: then nothing goes to the web or to a search engine, and nothing is typed or opened. So a question
never reaches the planner or a lookup from here, also when the model is not sure: it says so, and offers to look it up. What can
have changed since the model learned it says that it is from memory. Work ("use local AI to summarize this page") is done as ever,
only without a search (`stay_local` of the session, which holds for that one request).

  start(session, text, ask, ...)  carries the request out, in place of Session.start
  spec_here(session)              the planner's model if it runs on this Mac, else another one that does, else ""
  searches(session, cmd)          a line of the planner that would search the web (server/dispatch.py refuses it)
"""

from __future__ import annotations

import asyncio
import re
from contextlib import asynccontextmanager
from datetime import datetime
from types import SimpleNamespace
from urllib.parse import urlsplit

from ..about_page import page_about
from ..brain import careful_asks, from_memory, known, local_asks, lookup_asks, solver
from ..brain.look import _ask
from ..brain.unsure import may_be_unsure, unsure
from ..config import Config, _is_loopback, split_spec
from ..providers import get_provider
from ..providers._http import client
from ..websites import is_results

OLD = "From memory, as you asked. It may be out of date."
GUESS = "From memory, as you asked, and I am not sure of it."
GUESS_OLD = "From memory, as you asked. I am not sure of it, and it may be out of date."
ONLY_TODAY = "That changes from day to day, so the AI on this Mac can't know it. Shall I look it up?"
UNKNOWN = "The AI on this Mac does not know that. Shall I look it up?"
COULD_HURT = "I don't answer this from memory, because a wrong step could hurt someone. Shall I look it up?"
NO_MODEL = "There is no AI model on this Mac that I can use, so I did not send your request anywhere."
SLOW = "The AI on this Mac took too long to answer. Shall I look it up?"
SILENT = "The AI model on this Mac did not answer. Is Ollama running?"
WHAT = "What should the AI on this Mac answer? Say \u201cuse local AI\u201d and then your question."
ONE_BY_ONE = "That works for one question at a time: say \u201cuse local AI\u201d and then the question."
NO_PAGES = "I read web pages for a {what}, and you asked me to use only the AI on this Mac. Ask me again without that, and I will write it."
NO_SITE = "To find a website I have to search the web, and you asked me to use only the AI on this Mac. Ask me again without that, and I will open one."
HINT = "The user wants this done without the internet: never search the web, and open no page that they did not ask for."

SMALL = "ollama:qwen3.5:4b"
WAIT_S = 45.0  # nothing else answers here, and a Mac busy with another model took 14 s for "why is the sky blue"
NOT_A_WRITER = re.compile(r"embed|bge-|rerank|whisper|ocr|cloud|guard|-vl\b", re.I)
PROMPT = """Today is {today}. Someone asks: "{question}"

Answer from what you know, in the language that the question itself is written in, not one that it asks about. {shape} Write only the answer, without an introduction, without offers, and without a word about yourself or about how old your knowledge is. If it changes over the years, give the newest that you know of. Leave out every detail that you are not certain of. If you have no idea of the answer, reply only: LOOKUP"""


# ------------------------------------------------------------------ the model
def on_this_mac(spec: str, cfg) -> bool:
    """Whether the model behind this setting runs here. Ollama also passes requests on to models in a cloud, by their name."""
    vendor, model = split_spec(spec)
    if vendor == "fake":
        return True
    if vendor not in ("ollama", "lmstudio", "vllm", "openai-compatible") or re.search(r"[:-]cloud$", model, re.I):
        return False
    try:
        return _is_loopback(urlsplit(cfg.base_url(vendor)).hostname)
    except ValueError:
        return False


async def _installed(cfg) -> list[str]:
    """The names of the models that Ollama has on this Mac."""
    if not (api := solver._ollama_api(cfg)):
        return []
    try:
        got = await client(cfg.base_url("ollama")).get(f"{api}/tags", timeout=3)
        return [m["name"] for m in got.json()["models"] if not m.get("remote_host") and not m.get("remote_model")]
    except Exception:
        return []


async def spec_here(session) -> str:
    cfg = session.cfg or Config()
    if on_this_mac(cfg.provider, cfg):
        return cfg.provider
    there = [f"ollama:{name.removesuffix(':latest')}" for name in await _installed(cfg)]
    ours = [x for x in (SMALL, *solver.specs(cfg.solver)) if x in there]
    return next((x for x in ours or there if on_this_mac(x, cfg) and not NOT_A_WRITER.search(x)), "")


def sends_out(session) -> bool:
    """In a request that is to stay on this Mac: one of the models for problems is in a cloud, so none is asked."""
    cfg = session.cfg
    return getattr(session, "stay_local", False) and not all(on_this_mac(x, cfg) for x in solver.specs(cfg.solver))


@asynccontextmanager
async def _writer(session, b, soon: bool):
    """The larger model for a way of doing something or a problem, where Ollama runs here."""
    if solver._ollama_api(session.cfg or Config()) is None:
        yield None
        return
    async with session._larger(b, soon) as writer:
        yield writer


# ------------------------------------------------------------------ the answer
async def _sure(model, question: str, said: str) -> bool:
    """Whether the model holds what it said: how likely its bare answer was, else what it says of itself."""
    if from_memory.unread(said, question):
        return False  # a price, a model number, a phone number: nobody gives those from memory
    if known.checks_itself(question):
        short, sure = await known.bare(model, question)
        if not short:
            return False  # nobody checked it
        if sure is None:
            return not await known.wavers(model, question, said, short)
        return sure >= known.SURE and known.agrees(short, said, question)
    if lookup_asks.unfamiliar(question):
        return False
    return not may_be_unsure(question) or not await unsure(model, question)


async def answer(session, b, question: str) -> tuple[str, bool]:
    """(what is told, whether it is the answer, and not only an offer to look it up)."""
    if careful_asks.hazard(question):
        return careful_asks.with_the_number(question, COULD_HURT), False
    if local_asks.only_today(question):
        return ONLY_TODAY, False
    now = datetime.now()
    today = f"{now:%A}, {now.day} {now:%B %Y}" + (f", and the time is {now.hour % 12 or 12}:{now:%M %p}" if local_asks.of_the_clock(question) else "")
    how_to, why = known.wants_large(question), bool(known._WHY.match(question))
    large = how_to or solver.wants_stronger(question) or bool(solver._PROBLEM.search(question))
    shape = known.SHAPE_HOW if how_to else "" if local_asks.words_wanted(question) or large else known.SHAPE_WHY if why else known.SHAPE_FACT
    prompt = PROMPT.format(today=today, question=question.replace('"', "'"), shape=shape)
    said = ""
    async with _writer(session, b, large) as writer:
        if large and writer is not None and (careful := await writer()) is not None:
            said = await _ask(careful, prompt, None, 1200, known.LARGE_S, lines=True)
    if not said:
        said = await _ask(b.provider, prompt, None, 160 if shape == known.SHAPE_FACT else 420, WAIT_S, lines=True)
    if not said:
        return (SLOW, False) if await session._model_answers(b) else (SILENT, True)
    told = "" if re.search(r"\bLOOK ?UP\b", said) else known._plain(said)
    if not re.search(r"\w", told):
        return UNKNOWN, False
    old = local_asks.can_change(question)
    sure = local_asks.of_the_clock(question) or local_asks.words_wanted(question) or await _sure(b.provider, question, told)
    note = OLD if old and sure else GUESS_OLD if old else "" if sure else GUESS
    return f"{told}\n\n{note}" if note else told, True


def _before(session) -> str:
    """The question that "use local AI", said alone, means: the last request, when it was one."""
    from .looking import AGAIN_S

    rows = [h for h in session._history if h[4]] if session.history else []
    looked = session.looked if session._recent(session.looked, AGAIN_S) else None
    if looked is not None and sum(h[0] >= looked[0] for h in rows) <= 1:  # nothing else since: "and tomorrow?" in full
        return local_asks.the_question(looked[1])
    return local_asks.the_question(rows[-1][2]) if rows else ""


async def _whole(session, b, question: str) -> str:
    """With the names that it only points at: "and who was before him?"."""
    from .looking import AGAIN_S

    if (before := session._recent(session.looked, AGAIN_S)) and lookup_asks.goes_on(question):
        return await lookup_asks.together(b.provider, before, question)
    return await session.in_full(b, question) if session.history else question


# ------------------------------------------------------------------ the request
async def start(session, text: str, ask: local_asks.Local, mode=None, decider=None, user: bool = False):
    if ask.work and not page_about(ask.rest) and (spec := await spec_here(session)):
        session.stay_local = True
        try:
            other = None if spec == session.cfg.provider else spec  # the planner's model is in a cloud: one on this Mac does it
            told = await session.start(ask.rest, mode, provider=other, decider=decider, user=user)
        except BaseException:
            session.stay_local = False
            raise
        if session.turn_busy():
            session.job.add_done_callback(lambda _: setattr(session, "stay_local", False))
        else:
            session.stay_local = False
        return told
    session.forget_ahead()  # the screen is not needed, and the model is
    session.mode = mode or session.mode
    t = session.tasks.add(text, activate=True)
    if user:
        session.user_tasks.add(t.id)
    session.stopped.discard(t.id)
    session.current = t.id
    session.follow_up = False
    session.job = asyncio.create_task(run(session, t, ask))
    return session.describe(t)


async def run(session, t, ask: local_asks.Local) -> None:
    session.activity = session.stage_doing = "Writing the answer"
    offers = False
    try:
        await session.publish_tasks()
        await session.label("Thinking")
        question, words, answered = ask.rest, "", False
        if ask.kind == "always":
            words = ONE_BY_ONE
        elif ask.work and page_about(ask.rest):
            words = NO_SITE
        elif ask.kind == "again" and not (question := _before(session)):
            words = WHAT
        elif not (spec := await spec_here(session)):
            words = NO_MODEL
        b = SimpleNamespace(provider=None if words else get_provider(spec, session.cfg or Config()), said=[], answer=None, revising=False)
        if not words:
            question = await _whole(session, b, question)
            words, answered = await answer(session, b, question)
            offers = not answered
            # "Look it up" and "and of France?" mean this question from here on, and "yes" the offer.
            session.looked = session.clock.now(), question
            session.lookup_offer = (session.clock.now(), question) if offers else None
            session.offered_here = question if offers else ""
        if session.telemetry:
            session.telemetry.event("local_ai", kind=ask.kind, answered=answered)
        await session._told(b, words, answer=answered)
        session.tasks.note(words, t.id)
        session.expects_reply = offers
        if session.mode == "guide":
            session.guide_history.append((question[:300] or t.title[:300], words[:600]))
        else:
            session.remember(SimpleNamespace(id=t.id, title=question or t.title), words, words if answered else "")
            session.answer_looked_up = False
    except asyncio.CancelledError:
        await session._cancelled_job(t)
        raise
    except Exception as exc:
        await session.task_crashed(t, exc)
    session.tasks.done(t.id)
    session.current = None
    await session.publish_tasks(t.id, None, None, offers)
    await session.label("Listening")


def wanted(session, text: str) -> local_asks.Local | None:
    """The order in this request; None also for the rest of one that is being carried out."""
    return None if getattr(session, "stay_local", False) else local_asks.asked(text)


def no_pages(what: str) -> str:
    return NO_PAGES.format(what=what)


# ------------------------------------------------------------------ work without a search
_SEARCH_PAGE = re.compile(r"(?:^|[-\u2013\u2014|]\s*)(?:Google(?: Search)?|Bing|Brave Search|Ecosia|Startpage|Search)\s*(?:$|[\u2014\u2013|-])|\bat DuckDuckGo\b|^DuckDuckGo\b", re.I)
_ENGINE = re.compile(r"^(?:https?://)?(?:www\.)?(?:google\.\w+|bing\.com|duckduckgo\.com|search\.brave\.com|ecosia\.org|startpage\.com)/?\s*$", re.I)


def searches(session, cmd) -> bool:
    """A line that would search the web, in a request that is to stay on this Mac."""
    if not getattr(session, "stay_local", False):
        return False
    said = str(cmd.args.get("text", "")).strip()
    if cmd.verb in ("open", "type", "paste") and (is_results(said) or _ENGINE.match(said)):
        return True
    return cmd.verb in ("type", "paste") and bool(_SEARCH_PAGE.search(session.title_in_front()))
