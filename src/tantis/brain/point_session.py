"""The talking side of pointing: a question from the session, looks at the app, marks on it, and the next step when
the user has done one (28 December 2026). Finding is brain/pointing.py. Nothing is clicked and no model plans here."""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from contextlib import suppress

from . import pointing
from .known import OFFLINE
from .lookup import named_sources
from .point_asks import Ask, app_of
from .point_places import CLIENT_NAMES, DRAWN, known_how

LOOK_S = 4.0  # the first look after the app starts gets text recognition ready, which takes longer
MARK_S = 8.0
STEP_MARK_S = 25.0
FOLLOW_S = 240.0  # then no next step is waited for any more
IDLE_S = 90.0  # nor after this long without the user doing anything
TICK_S = 1.0
SETTLE_S = 0.45  # after a click, for the menu or page to be there
MAX_STEPS = 8


# "press Shift+6", "hit Tab": a key has no place on the screen
_KEYS = re.compile(r"^(?:(?:ctrl|control|cmd|command|shift|alt|option|opt|fn|win|⌘|⌥|⌃|⇧)\b[\s+-]*)+\S{0,8}$|^(?:f\d\d?|tab|enter|return|space(?:bar)?|esc(?:ape)?|delete|[a-z0-9])(?: key)?$|\bkey$", re.I)


def step_target(step: str) -> str:
    """The name that a step written in words says to press: "Choose File > Export" -> "File > Export"."""
    name = _named(step)
    return "" if _KEYS.search(name) or _NO_NAME.search(name) or _THEIR_WORK.search(name) else name


# "open your document", "select the edges you want": not the name of anything on the screen
_NO_NAME = re.compile(r"^(?:your|a|an|the|this|that|these|those|where|what|which|any|all|some|it)\b|\b(?:you|they|want)\b", re.I)


_LEAD_VERB = re.compile(r"^[^>]*?\b(?i:click|open|choose|select|go to|use)\s+(?i:on\s+)?(?i:the\s+)?(?=[A-Z0-9])")
# "Select the clip", "Click the edge": what they work on, not a button of that name (Resolve has a Clip menu)
_THEIR_WORK = re.compile(r"^(?:clips?|objects?|cells?|text|faces?|edges?|slides?|lines?|shapes?|layers?|files?|images?|pictures?|profiles?|bod(?:y|ies)|curves|playhead|table|video|sketch|model|mesh|title|document)$")


def _named(step: str) -> str:
    text = " ".join(str(step or "").split())
    if m := re.search(r"[A-Z][\w&'+-]*(?: [\w&'+-]+){0,3}?(?:…|\.\.\.)?(?:\s*(?:>|→|▸)\s*[A-Z0-9][\w&'+.-]*(?: [A-Z0-9][\w&'+-]*){0,3}(?:…|\.\.\.)?)+", text):
        path = re.sub(r"\s*(?:>|→|▸)\s*", " > ", m[0])
        # "Press E or select Solid > Create > Extrude.": the words before the first menu, and the full stop, are no part of it
        return _LEAD_VERB.sub("", path).rstrip(".")
    if m := re.search(r"[\"“]([^\"”]{1,40})[\"”]|(?<!\w)'([^']{2,40})'(?!\w)", text):
        return m[1] or m[2]
    m = re.search(
        r"\b(?:click|open|choose|select|press|tap|hit|go to|switch to|pick|use|enable|check|drag|expand|toggle)\s+(?!to\b|on or\b)(?:on\s+)?(?:the\s+)?"
        r"(.+?)(?=\s+(?:button|tab|menu|icon|arrow|option|panel|drop-?down|checkbox|field|in|at|on|from|to|and(?!\s+(?-i:[A-Z]))|or|near|which|under|of)\b|[,.;:(]|$)",
        text,
        re.I,
    )
    if not m:
        return ""
    name = m[1].strip()
    tail = text[m.end() :].lstrip()
    if (noun := re.match(r"(page|workspace)\b", tail, re.I)) and noun:
        name += " " + noun[1].lower()
    return name if len(name.split()) <= 5 else ""


def _inside(spot, x: int, y: int, slack: int = 6) -> bool:  # menu rows stand close: the ring's width and no more
    rx, ry, w, h = spot.rect
    return rx - slack <= x <= rx + w + slack and ry - slack <= y <= ry + h + slack


def placed(name: str, words: str, app: str, look) -> pointing.Found:
    """Where a step is done. What hides behind something ("Switch to Edit Mode" is in the mode menu) is shown by the first
    place of the way there, when the table knows it (seen 28 December 2026 in Blender)."""
    found = pointing.locate(name, app, look)
    if not found and (way := known_how(app, words)) and way[0][0] and way[0][0] != name:
        return pointing.locate(way[0][0], app, look) or found
    return found


class Pointer:
    """One per session. `session` gives request() and emit()."""

    def __init__(self, session):
        self.s = session
        self.follower: asyncio.Task | None = None
        self.clicks: asyncio.Queue = asyncio.Queue()
        self.shown = ""  # the id of the marks that are up
        self.asked_t = 0.0
        self.sources, self.read_on = "", []

    # ------------------------------------------------------------------ the wire
    async def look(self, app: str, front: str, words=False, picture=False, light=False) -> pointing.Look | None:
        names = list(CLIENT_NAMES.get(app, ())) or ([app] if app else ([front] if front else []))
        key = "pt_" + uuid.uuid4().hex
        data = {"query_id": key}
        if names:
            data["names"] = names
        data |= {k: True for k, on in (("words", words), ("picture", picture), ("light", light)) if on}
        reply = await self.s.request(key, "point.query", LOOK_S if not words else 30.0, **data)
        return pointing.Look.read(reply) if isinstance(reply, dict) else None

    async def show(self, spots, seconds=MARK_S, watch=False):
        self.shown = "p_" + uuid.uuid4().hex[:12]
        marks = [{"x": s.rect[0], "y": s.rect[1], "w": s.rect[2], "h": s.rect[3], "label": pointing.label(s)} for s in spots[:4]]
        await self.s.emit("point.show", id=self.shown, marks=marks, seconds=seconds, watch=watch)

    def event(self, data: dict) -> None:
        """`point.event`: the user clicked while marks showed or a step was waited for, or pressed Esc."""
        if data.get("kind") == "dismiss":
            if self.follower is not None:
                self.follower.cancel()  # it takes its marks down itself
            return
        if data.get("kind") == "click" and type(data.get("x")) is int and type(data.get("y")) is int:
            self.clicks.put_nowait((data["x"], data["y"]))

    async def cancel(self) -> None:
        """A new request or a stop: the marks go and no further step is shown."""
        task, self.follower = self.follower, None
        if task is not None and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
        if self.shown:
            self.shown = ""
            with suppress(Exception):
                await self.s.emit("point.show", id="none", marks=[])

    # ------------------------------------------------------------------ finding
    async def find(self, thing: str, app: str, front: str) -> tuple[pointing.Look | None, pointing.Found, str]:
        """(the look, what was found, the app). A drawn app's words are read at once; another app's only when its
        controls give nothing to go by."""
        drawn = app in DRAWN
        look = await self.look(app, front, words=drawn, picture=app == "Blender")
        if look is None:
            return None, pointing.Found([]), app
        app = app or app_of(look.app) or look.app
        if not drawn and app in DRAWN:  # an app whose name was not known beforehand
            look = await self.look(app, front, words=True, picture=app == "Blender") or look
        found = await asyncio.to_thread(pointing.locate, thing, app, look)  # icons in a picture: half a second (Blender)
        if not found and look.app and app not in DRAWN and len(look.elements) < 12:
            look = await self.look(app, front, words=True) or look
            found = await asyncio.to_thread(pointing.locate, thing, app, look)
        return look, found, app

    async def answer(self, ask: Ask, front: str) -> str | None:
        """Mark what was asked for and say where it is. None: not for this, the request goes on as before."""
        self.asked_t = time.monotonic()
        look, found, app = await self.find(ask.thing, ask.app or app_of(front), front)
        if look is None:
            return None if not ask.sure else "I could not look at the screen."
        if found:
            if not ask.sure and found.spots[0].source == "words":
                return None
            await self.show(found.spots)
            self.log(f"mark after {time.monotonic() - self.asked_t:.2f} s by {found.spots[0].source}")
            return pointing.sentence(found, look, ask.thing)
        if not ask.sure:
            return None
        self.log(f"not found after {time.monotonic() - self.asked_t:.2f} s")
        if not look.warming and not found.covered and (there := pointing.elsewhere(ask.thing, app, look)):
            way, said = there
            if way:
                await self.show(way.spots[:1])
            return said
        if found.covered:
            return f"It is in {look.app}, which is behind another window. Bring it to the front and ask again."
        return pointing.not_found(ask.thing, app, look)

    def log(self, line: str) -> None:
        from ..server.session import log

        log("point: " + line)

    # ------------------------------------------------------------------ step by step
    async def steps_for(self, ask: Ask, app: str, lookup) -> tuple[list[tuple[str, str]], str]:
        """([(name to point at, what to do)], an answer in words). `lookup`: a call that reads the steps on the web,
        or None. The table comes first: it is sure and takes no time."""
        if steps := known_how(app, ask.thing):
            return steps, ""
        if lookup is not None:
            question = ask.words if ask.app else f"{ask.words} in {app}"
            looked = None
            with suppress(Exception):
                looked = await lookup(question)
            if looked is not None:
                steps = [(step_target(s), " ".join(str(s).split())) for s in list(getattr(looked, "steps", None) or [])[:MAX_STEPS] if str(s).strip()]
                read_on = named_sources(getattr(looked, "sources", None) or [])
                note = f"\n\n{OFFLINE}" if not read_on and getattr(looked, "why", "") == "offline" else ""
                if steps:
                    self.read_on, self.sources = read_on, note
                    return steps, ""
                if answer := str(getattr(looked, "answer", "") or "").strip():
                    self.read_on = read_on
                    return [], answer + note
        return [], ""

    async def guide(self, ask: Ask, front: str, lookup=None) -> str | None:
        """The steps in the bubble and the first one marked; the rest follow as the user goes. None: no steps are
        known and the menus have nothing of that name."""
        self.asked_t = time.monotonic()
        app = ask.app or app_of(front)
        look = await self.look(app, front, words=app in DRAWN, picture=app == "Blender")
        app = app or (app_of(look.app) or look.app if look else "")
        if look is None or not app:
            return None
        self.sources, self.read_on = "", []  # what is said after steps, and the sites they were read on: a small line in the bubble, not the text
        steps, answer = await self.steps_for(ask, app, lookup)
        # An app that is not open (or not on this Mac) is still explained; only the pointing waits (28 December 2026).
        later = "" if look.app else f"\n\nOpen {app} and ask again, and I'll show you where."
        if not steps:
            if answer:
                return answer + later
            if later:  # nothing known: a lookup that found nothing is answered for by the session
                return None if lookup is not None else f"I don't know the steps for that by myself. Open {app} and ask again, and I'll look for it there."
            found = await asyncio.to_thread(pointing.locate, ask.thing, app, look)
            if not found:
                return None
            await self.show(found.spots)
            return pointing.sentence(found, look, ask.thing)
        said = " ".join(f"{i}. {s.rstrip('.')}." for i, (_, s) in enumerate(steps, 1)) if len(steps) > 1 else steps[0][1]
        if later:
            return said + self.sources + later
        # Steps that name nothing on the screen ("Open your document") are only said.
        total = len(steps)
        marked = [(name, words, k) for k, (name, words) in enumerate(steps) if name]
        if app == "System Settings" and len(marked) > 1 and pointing.locate(marked[-1][0], app, look):
            marked = marked[-1:]  # its page is open: only the last step is left
        target = marked[0][0] if marked else ""
        found = placed(target, marked[0][1], app, look) if target else pointing.Found([])
        if found:
            await self.show(found.spots[:1], seconds=STEP_MARK_S if len(marked) > 1 else MARK_S, watch=len(marked) > 1)
            self.log(f"step {marked[0][2] + 1} of {total} after {time.monotonic() - self.asked_t:.2f} s")
        elif target and look.warming:
            said += " I am still getting ready to read the words on screen, so I can't mark it yet. Ask again in half a minute."
        elif target:
            said += f" I don't see {target.split(' > ')[-1]} on screen right now."
        if len(marked) > 1:
            self.forget_clicks()
            self.follower = asyncio.create_task(self.follow([(name, words, k, total) for name, words, k in marked], app, front, found, look))
        return said + self.sources

    async def follow(self, steps, app, front, found, first) -> None:
        """Mark each next step when the one before is done: the user clicked the mark, or the next thing has appeared.
        Only what was not there before counts as appeared, so a word that stood on the screen all along is no step."""
        try:
            await self._follow(steps, app, front, found, first)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.log(f"following stopped: {type(exc).__name__}")
        finally:
            if self.follower is asyncio.current_task():
                self.follower, self.shown = None, ""
                with suppress(Exception):
                    await self.s.emit("point.show", id="none", marks=[])

    async def _follow(self, steps, app, front, found, look) -> None:
        start = last = time.monotonic()
        i = 0
        stamp = ""
        while i + 1 < len(steps) and time.monotonic() - start < FOLLOW_S and time.monotonic() - last < IDLE_S:
            here = found.spots[0] if found else None
            clicked = None
            with suppress(TimeoutError):
                async with asyncio.timeout(TICK_S):
                    clicked = await self.clicks.get()
            done = bool(clicked and here and _inside(here, *clicked))
            if clicked:
                last = time.monotonic()
                await asyncio.sleep(SETTLE_S)
            else:
                light = await self.look(app, front, light=True)
                if light is None or light.stamp == stamp:
                    continue
                stamp = light.stamp
            target = steps[i + 1][0]
            now = await self.look(app, front, words=app in DRAWN, picture=app == "Blender")
            if now is None:
                continue
            words = steps[i + 1][1]
            next_found = placed(target, words, app, now) if target else pointing.Found([])
            before = placed(target, words, app, look) if target else pointing.Found([])
            fresh = [s for s in next_found.spots if not any(pointing._same_place(s.rect, o.rect) for o in before.spots)]
            # A bare word that stood there before the click is not what the click brought: Blender's outliner also says
            # "Cube" (seen 28 December 2026, before the submenu had opened).
            known = [s for s in next_found.spots if s.source != "words"]
            if done and (fresh or known):
                chosen = fresh or known
            elif fresh and not before:
                chosen = fresh  # it has appeared: a menu opened, a page changed
            elif done and not next_found:
                # the step is done and the next one is in words only, or not on screen yet
                i += 1
                found, look = pointing.Found([]), now
                await self.say_step(steps, i)
                continue
            else:
                continue
            i += 1
            found, look = pointing.Found(chosen[:1]), now
            self.forget_clicks()  # one made before this mark was up was on the mark before
            await self.show(found.spots, seconds=STEP_MARK_S, watch=i + 1 < len(steps))
            await self.say_step(steps, i)
        if i + 1 >= len(steps) and found:
            with suppress(TimeoutError):  # the last mark stays until it is clicked
                async with asyncio.timeout(STEP_MARK_S):
                    await self.clicks.get()

    def forget_clicks(self) -> None:
        while not self.clicks.empty():
            self.clicks.get_nowait()

    async def say_step(self, steps, i) -> None:
        _, words, k, total = steps[i]
        await self.s.emit("say", text=f"Step {k + 1} of {total}: {words}")
