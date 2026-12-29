"""The session's side of Hidden Lookup: whether a request is looked up, asking the app, the dark liquid's on and off, and the
answer. The search itself is brain/lookup.py, the words that lead here are brain/lookup_asks.py.

Nothing is typed or clicked, and no browser is opened. Where the app has no page reader, all goes on as before.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import replace

from .. import online
from ..brain import careful_asks, choosing, known, lookup, lookup_asks, named_lookup, solver, thing_asks
from ..brain.look import _ask
from ..brain.loop import RunResult
from ..brain.research_paper import SOLVER
from ..brain.unsure import unsure
from ..providers import get_provider

ASK_S = 60
AGAIN_S = 600.0  # so long "look it up" and "and tomorrow?" mean the question before
OFFER_S = 90.0
_YES = re.compile(r"^\W*(?:(?:yes|yeah|yep|yup|sure|ok|okay|please|go ahead|do it)\b[\s,.!]*)+(?:(?:please|thanks|do that|search)\b[\s.!]*)*$", re.I)
_POINTS_BACK = re.compile(r"\b(?:it|he|she|they|him|her|them|his|its|their|that|those)\b", re.I)
_MESSAGES = re.compile(r"\b(?:messages?|texts?|texted|e-?mails?|mail|reply|replied|inbox)\b|\b(?:tell|ask|text) (?-i:[A-Z])\w+", re.I)
_WHY = {
    "robot check": "the search site asked whether I am a robot, and I do not answer that",
    "no page": "the search page did not load",
    "nothing found": "the pages I read do not say it",
}

NOT_SENT = "I did not look that up: it holds something of yours that I will not send to a search engine."


class Looking:
    """Mixed into Session."""

    looked: tuple[float, str] | None = None  # (when, the question that was looked up)
    lookup_offer: tuple[float, str] | None = None  # (when, the question the browser was offered for)
    stay_local = False  # "use local AI to ...", for that one request: nothing is looked up (server/locally.py)
    offered_here = ""  # the question that the AI on this Mac could not answer: "yes" looks it up where nobody sees it

    def can_look_up(self, b=None) -> bool:
        cfg = getattr(b, "cfg", None)
        return bool(
            "page.read" in self.capabilities and not self.local and not self.target_app and self.mode != "guide"
            and (b is None or cfg is not None and not cfg.guide and not cfg.dry_run and getattr(b.provider, "brief", False))
        )  # fmt: skip

    def looks_up_here(self, mode: str, decider=None) -> bool:
        """Before there is a brain: whether this run looks things up itself. Where it does not, a spoken search stays instant."""
        if mode == "dry-run":
            return False
        try:
            return bool(getattr(get_provider(self.cfg.provider, self.cfg), "brief", False))
        except Exception:
            return False

    def _from_a_message(self, said: str, typed: str) -> bool:
        """The words were filled in from earlier requests, and one of those wrote to somebody or read their messages."""
        if said.rstrip(" .?!") == typed.rstrip(" .?!"):
            return False
        return any(_MESSAGES.search(q) for q, _, _ in self.history[-6:])

    def _recent(self, kept: tuple[float, str] | None, seconds: float) -> str:
        return kept[1] if kept is not None and self.clock.now() - kept[0] <= seconds else ""

    def looks_it_up(self, b, text: str) -> bool:
        """By its words alone: then no other reading of the request is wanted (no instant search, no rewording)."""
        if not self.can_look_up(b):
            return False
        if lookup_asks.uses(text) is not None or lookup_asks.current(text):
            return True
        said = text.strip()
        if _YES.match(said):
            return bool(self._recent(self.lookup_offer, OFFER_S))
        return bool(self._recent(self.looked, AGAIN_S) and (lookup_asks.AGAIN.match(said.rstrip(" .?!")) or lookup_asks.goes_on(said)))

    async def check_lookup(self, b, t, task: str) -> tuple[str, RunResult | None]:
        """(the request, what came of looking it up). Without a result the request goes on as before, maybe in other words."""
        offered, self.lookup_offer = self._recent(self.lookup_offer, OFFER_S), None
        if self.stay_local or not self.can_look_up(b) or self.form_waits():  # "in Chicago" may answer the form's question
            return task, None
        said, typed = task.strip(), t.title.strip()
        yes = bool(offered and _YES.match(typed))
        if yes and offered != self.offered_here:
            return f"Search Google for {offered}", None
        before = self._recent(self.looked, AGAIN_S)
        named = offered if yes else lookup_asks.uses(typed)
        if named is None:
            named = lookup_asks.uses(said)
        again = bool(lookup_asks.AGAIN.match(typed.rstrip(" .?!")))
        how, question = "said", f"look up {named}" if named else ""
        if again or named == "":
            earlier = self.history
            last = earlier[-1][0] if earlier else ""
            # Only a question: "look it up" after a message that was sent must not send its words to a search engine.
            question = before or (last if lookup_asks.asked(last) or lookup_asks.current(last) or lookup_asks.may_ask_model(last) else "")
        if named is None and (again or lookup_asks.asked(said)):
            # The owner, 28 December, afternoon: "look up ..." is to be seen, on the screen. Only "use look up" stays hidden.
            question = question if again else said
            if not question:
                return task, None
            if lookup.private(question):
                return task, await self._told(b, NOT_SENT)
            if await online.offline():
                return task, await self._from_memory(b, question)
            return f"Search Google for {lookup.without_the_order(question).rstrip(' .?!')}" if again else task, None
        if question:
            pass
        elif not question and before and lookup_asks.goes_on(typed):
            question = await lookup_asks.together(b.provider, before, typed)
        elif not question and careful_asks.hazard(said):  # never from memory, however sure
            how, question = "hazard", said
        elif not question and lookup_asks.current(said):
            how, question = "current", said
        elif not question and lookup_asks.may_ask_model(said):
            if lookup_asks.unfamiliar(said) or choosing.of_shops(said):
                how, question = "unsure", said
            else:
                async with self._larger(b, known.wants_large(said)) as writer:
                    # A fact with one answer is checked while it is answered: asking first took half a second more.
                    if not known.checks_itself(said) and await self._not_sure(b, said):
                        how, question = "unsure", said
                    elif not solver.wants_stronger(said) and not (_POINTS_BACK.search(said) and self.history):  # "why did he do that": the one before
                        await self.doing("Writing the answer")
                        if answer := await known.answer(b.provider, said, writer=writer):
                            return task, await self._told(b, answer, answer=True)
                        if not await self._model_answers(b):
                            return task, None  # not a question for the web: the planner says what is wrong
                        how, question = "unsure", said  # it stopped itself before it was wrong
        if not question and how == "said" and lookup_asks.finds_out(said) and not lookup_asks.may_ask_model(said):
            how, question = "unsure", said
        if not question or how != "said" and self._from_a_message(said, typed):
            return task, None
        if lookup.private(question):
            if how != "said":
                return task, None
            return task, await self._told(b, NOT_SENT)
        if await online.offline():
            return task, await self._from_memory(b, question)
        looked = await self.hidden_lookup(b, question)
        if looked is None:  # the user said no
            return (task, None) if how in ("unsure", "hazard") else (task, await self._told(b, "OK, I did not look it up."))
        if not looked:
            if looked.why == "nothing found" and not await self._model_answers(b):
                return task, None  # "the pages do not say it" would be untrue: nobody read them
            self.lookup_offer = self.clock.now(), question
            why = _WHY.get(looked.why, "that did not work")
            return task, await self._told(b, careful_asks.with_the_number(question, f"I could not look that up: {why}. Shall I search for it in your browser?"), asks=True)
        self.looked = self.clock.now(), question
        self.read_on = tuple(looked.sources)  # "open a website about the one you recommended": one of these may be it
        return task, await self._told(b, careful_asks.with_the_number(question, looked.answer), answer=True, sources=lookup.named_sources(looked.sources))

    async def _from_memory(self, b, question: str) -> RunResult:
        """Without the internet: what the models here know of it, and that nobody checked it. No liquid, no page, no question."""
        if self.telemetry:
            self.telemetry.event("lookup", found=False, why="offline")
        question = lookup.without_the_order(question)
        if careful_asks.hazard(question):
            return await self._told(b, careful_asks.with_the_number(question, careful_asks.NOT_FROM_MEMORY))
        if known.only_online(question):
            return await self._told(b, known.ONLY_ONLINE)
        await self.doing("Writing the answer")
        async with self._larger(b, known.wants_large(question)) as writer:
            said = await known.offline_answer(b.provider, question, writer=writer)
        if not said:
            return await self._told(b, careful_asks.with_the_number(question, known.ONLY_ONLINE))
        return await self._told(b, careful_asks.with_the_number(question, f"{said}\n\n{await known.note_for(b.provider, question, said)}"), answer=True)

    async def steps_from_memory(self, b, question: str) -> lookup.Looked:
        """The same for "how do I ..." in a program, where the steps are pointed out."""
        async with self._larger(b, True) as writer:
            said = await known.offline_answer(b.provider, question, writer=writer, steps=True)
        rows = [m[1].strip() for row in said.splitlines() if (m := re.match(r"\s*(?:\d{1,2}[.)]|[-*•])\s+(.+)", row))]
        return lookup.Looked(steps=rows[:8], why="offline")

    @asynccontextmanager
    async def _larger(self, b, soon: bool = False):
        """A way to the larger model for whoever needs it, which is dropped from memory afterwards if it was used. `soon`: it will
        be wanted (a how-to), so it is loaded while the question is still being looked at, or searched for: some five seconds."""
        made: list = []

        async def writer():
            if not made:
                made.append(await solver.make(replace(self.cfg, solver=SOLVER), eyes=b.provider))
            return made[0]

        async def load():
            if (model := await writer()) is not None:
                await _ask(model, "Reply OK", None, 1, 20.0)

        loading = asyncio.create_task(load()) if soon else None
        try:
            yield writer
        finally:
            if loading is not None:
                loading.cancel()
                with suppress(BaseException):
                    await loading
            if made and made[0] is not None:
                self.release_solver(SOLVER)

    async def _model_answers(self, b) -> bool:
        """An empty answer can be a model that is not running: `_ask` says nothing about which."""
        return bool(await _ask(b.provider, "Reply with the word OK.", None, 4, 20.0))

    async def _not_sure(self, b, text: str) -> bool:
        found = await unsure(b.provider, text)
        if self.telemetry:
            self.telemetry.event("unsure", looked_up=found)
        return found

    async def _told(self, b, words: str, *, answer: bool = False, asks: bool = False, sources: list[dict[str, str]] | None = None) -> RunResult:
        more = {**({"written": True} if answer else {}), **({"sources": sources} if sources else {})}
        await self.emit("say", text=words, **more)
        b.said.append(words)
        if answer or asks:
            b.answer = words  # follow-ups know it, and a question of ours waits for the reply
        return RunResult("done", words)

    async def hidden_lookup(self, b, question: str, *, steps: bool = False, name: str = "") -> lookup.Looked | None:
        """Look it up where nobody sees it. `name`: of the one thing that it is about (named_lookup.py). None when the user said no, or the app has no page reader. The app is told when it
        begins and, however it ends, when it is over."""
        if "page.read" not in self.capabilities or self.local or self.stay_local:
            return None
        if "lookup" in self.capabilities:
            key = uuid.uuid4().hex
            await self.label("Waiting for you")
            self.asking = (key, question)
            try:
                said = await self.request(key, "confirm.request", ASK_S, confirm_id=key, cmd_id=key, summary=f"Look up \u201c{lookup.without_the_order(question)[:160]}\u201d online", countdown_s=ASK_S, lookup=True)
            finally:
                self.asking = None
            await self.label("Working")
            if said is not True:
                return None
        try:
            await self.emit("computer.label.updated", label=self.status or "Working", detail="Looking it up", lookup=True)
            if name and named_lookup.keys(name)[0]:
                looked = await named_lookup.look_up(question, name, self.page_source, b.provider, priced=thing_asks.asks_the_price(question), progress=self.doing)
            else:
                async with self._larger(b, steps or lookup.is_how_to(question) or lookup.wants_more(question) or choosing.writes(lookup.without_the_order(question))) as writer:
                    looked = await lookup.look_up(question, self.page_source, b.provider, steps=steps, progress=self.doing, writer=writer)
        finally:
            with suppress(Exception):  # a client that is gone must not hide why this ended
                await self.emit("computer.label.updated", label=self.status or "Working", lookup=False)
        if self.telemetry:
            self.telemetry.event("lookup", found=bool(looked), why=getattr(looked, "why", ""))
        return looked
