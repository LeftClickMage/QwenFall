"""Passing the page in front on: its link to somebody in Messages, or to the clipboard (sharing.py).

The message goes the way every message goes (brain/steps.py `_find_chat`): the person is searched in Messages, their
conversation is seen open before a word is typed, the text is read back from the message field, and Return goes through
the safety gate under the task "Send a message to <name>", so the settings decide whether it is asked. No model writes
a line of it: a 4B that types an address by itself gets a letter of it wrong.
"""

from __future__ import annotations

import asyncio
import subprocess
import time
from contextlib import suppress
from dataclasses import replace

from .. import activity as words_for
from .. import heard_names, instant, sharing
from ..clock import ActionTiming
from ..commands import NORM1000, Command, LineParser, quote
from ..platforms import resolve_platform
from ..skips import seek_bar, video_at
from .loop import CLICKS
from .answers import is_their_chat, same_name

STEPS = 22  # turns of the chat steps; a clean run takes six, a name heard wrong up to seven more


def wanted(session, text: str, mode: str) -> sharing.Share | None:
    """The share that `text` asks for, when it can be carried out here: the page in a browser, on a Mac."""
    share = sharing.asked(text)
    if share is None or share.how == "mail" or mode == "guide" or resolve_platform(session.platform) != "macos" or session.local:
        return None
    front = session.state.get("frontmost_app")
    if not instant.is_browser(session.target_app or (front if isinstance(front, str) else None)):
        return None
    if "ax.query" not in session.capabilities:
        return None  # an app that cannot read the address
    if (share.how != "copy" or share.time) and mode not in ("drive", "dry-run"):
        return None  # in the background Messages cannot be brought up and watched, nor the pointer woken over the video
    if share.it and session.history:
        return None  # "it" may be what was just found or written
    return share


def start(session, text: str, share: sharing.Share, mode: str | None = None, decider=None, user: bool = False, body: str = ""):
    """Run it as a task of its own, like an instant command; the message asks and stops as a task does."""
    session.mode = mode or session.mode
    t = session.tasks.add(text, activate=True)
    if user:
        session.user_tasks.add(t.id)
    session.stopped.discard(t.id)
    session.current = t.id
    session.autopilot = share.how != "messages"  # a message is a series of steps: asked once, as in any task
    session.autopilot_declined = False
    session.quit_said = session.close_said = None
    session.job = asyncio.create_task(run(session, t, share, decider, body))
    return session.describe(t)


class _No(Exception):
    """Why nothing was passed on, said to the user as it is."""


class _Declined(Exception):
    """The user said no to the question, or the gate said it for them: no error."""


async def address_of(session, share: sharing.Share) -> str:
    """The cleaned address of the page in front, at the video's time when that is asked for."""
    raw = None
    for _ in range(3):  # a browser lists nothing the first time that it is asked
        if raw := await session.page_address():
            break
        await asyncio.sleep(0.3)
    seconds = None
    if share.time:
        if not sharing.is_video(raw or ""):
            raise _No("This is no YouTube video, so there is no time to start at.")
        at = await video_time(session)
        if at is None:
            raise _No("I cannot see how far the video is, so I did nothing. Move the pointer over it and ask again.")
        seconds = at[0]
    if not (address := sharing.clean(raw or "", seconds)):
        raise _No("I cannot read the address of this page, so I did nothing.")
    return address


async def video_time(session) -> tuple[int, int] | None:
    """Where the video is. YouTube writes it into its bar only while the bar shows (28 December: 5 s later the same
    second), so the pointer goes over the video first."""

    async def bar():
        if (frame := session.ring.newest()) is not None:
            with suppress(Exception):
                async with asyncio.timeout(2.0):
                    return await session.controls(frame)

    controls = await bar()
    if (slider := seek_bar(controls)) is None:
        return None
    if session.mode == "drive":
        b = session.direct_brain()
        await b.raw([f"move {slider['x'] + slider['w'] // 2} {max(1, slider['y'] - 40)}"])
        await asyncio.sleep(0.4)
        controls = await bar() or controls
    return video_at(controls)


def to_clipboard(text: str) -> None:
    subprocess.run(["/usr/bin/pbcopy"], input=text.encode(), timeout=5, check=True)


async def run(session, t, share: sharing.Share, decider=None, body: str = ""):
    summary = None
    session.activity = session.stage_doing = "Copying the link" if share.how == "copy" else "Sharing the page"
    try:
        async with asyncio.timeout(session.cfg.max_seconds):
            await session.publish_tasks()
            await session.label(words_for.BEGIN if share.how == "messages" else session.activity)
            await session.fresh()
            if session.ring.newest() is None and await session.ring.wait_first() is None:
                raise _No("No screen frame yet: Tantis needs Screen Recording to act.")
            if share.vague and not body and sharing.own_content(await session.page_address() or ""):
                # "Send this to Nora" over a mail or a document: that is planned, as before.
                return await session.plan(session.brain(None, decider, planning=True), t, None, None)
            address = "" if body else await address_of(session, share)  # kept from before the question who was meant
            if share.how == "copy":
                if session.mode != "dry-run":
                    to_clipboard(address)
                summary = f"Copied {address}"
            elif session.mode == "dry-run":
                summary = f"Would send {body or address} to {share.who} in Messages"
            else:
                summary = await message(session, share, body or f"{share.words} {address}".strip(), decider)
                if share.hold:
                    await session.emit("say", text=summary)
        session.tasks.note(summary, t.id)
        if share.how == "copy":
            await session.emit("say", text="Link copied")
    except _No as why:
        session.stopped.add(t.id)
        session.tasks.note(str(why), t.id)
        await session.emit("error", code="instant", message=str(why))
        await session.emit("say", text=str(why))
    except _Declined:
        session.stopped.add(t.id)
        session.tasks.note("Not sent.", t.id)
        await session.emit("say", text="Not sent.")
    except TimeoutError:
        session.stopped.add(t.id)
        session.tasks.note("Task exceeded its time limit", t.id)
        await session.emit("error", code="timeout", message="Task exceeded its time limit")
    except asyncio.CancelledError:
        await session._cancelled_job(t)
        raise
    except Exception as exc:
        await session.task_crashed(t, exc)
    session.tasks.done(t.id)
    session.current = None
    await session.publish_tasks(t.id, None, summary)
    await session.label("Listening")


async def mail_hint(session, b, task: str) -> None:
    """ "Email this to Nora": a mail is written by the model, as before. It gets the page's address whole: what it
    sees of one is shortened (brain/pages.shown)."""
    share = sharing.asked(task)
    front = session.state.get("frontmost_app")
    if share is None or share.how != "mail" or "ax.query" not in session.capabilities or session.local:
        return
    if not instant.is_browser(session.target_app or (front if isinstance(front, str) else None)):
        return
    with suppress(_No):
        address = await address_of(session, share)
        b.hints.append(f"The page to mail to {share.who} is at {address} - put exactly that address into the mail's text.")


def _brain(session, decider):
    """A brain with the eyes that look for the conversation; no key for the model: the steps need none to type."""
    try:
        return session.brain(None, decider, planning=True)
    except Exception:
        return session.direct_brain(decider)


async def message(session, share: sharing.Share, body: str, decider=None) -> str:
    """`body` to `share.who`, through the steps of a message that the user asks for."""
    who = share.who
    b = _brain(session, decider)
    b.space = NORM1000  # the chat steps write their clicks on that grid
    b._leads = lambda: True  # also with a model that writes long turns: here no model writes any
    b.task = task = f"Send a message to {who}"  # what the gate judges Return by
    b._held_message = f"type {quote(body)}"
    b._log("share_message", chars=len(body), time=share.time)
    session.planning = b  # the user's own input stops it, as a task
    try:
        opened = False
        for _ in range(STEPS):
            if b._stopping():
                raise _No("Stopped, so I sent nothing.")
            await session.fresh()
            frame = session.ring.newest()
            if b.frontmost_app() != "Messages":
                if opened:
                    raise _No("Messages is no longer in front, so I sent nothing.")
                opened = True
                await _run(b, 'open "Messages"', frame, task)
                await session.comes_to_front(b, "Messages")
                continue
            opened = True
            if share.hold and b._chat_find == "written":
                if await b._until(lambda: b._written_in(body), 1.5) != "message":
                    raise _No(f"I cannot see the link in the message to {b._chat_pick[0] or who}. Please look at it. Nothing was sent.")
                return f"The link is in the message to {b._chat_pick[0] or who}. I did not send it."
            said = await b._find_chat(frame)
            task = b.task  # with the name as it is written, when it was heard wrong
            if not said:
                raise _No(f"I could not open the conversation with {who}, so I sent nothing.")
            stage = b._chat_find
            parser = LineParser(width=frame.width, height=frame.height, space=NORM1000)
            commands = [c for c in parser.feed(said + "\n") if isinstance(c, Command)]
            for cmd in commands:
                if cmd.verb == "say":
                    if session.name_ask is not None:
                        session.name_ask.share, session.name_ask.body = share, body
                    raise _No(cmd.args["text"])
                if cmd.verb == "done":
                    return cmd.args["text"]
                if cmd.verb == "press" and stage == "sent":
                    meant = b._chat_pick[0] or who
                    if (title := await b._chat_title(meant)) and not is_their_chat(meant, title):
                        raise _No(f"Another conversation came up, so I did not send it. The text for {who} is in its field.")
                why = await _run(b, cmd, session.ring.newest() or frame, task)
                if why == "stale" and stage == "picked":
                    break  # `_find_chat` sees that the click did not run, and makes it again
                if why == "deny":
                    raise _Declined
                if why:
                    raise _No(f"A step did not run, so I did not send the message to {who}.")
                if cmd.verb in CLICKS and stage == "picked" and (same_name(who.split()[0], str(cmd.args)) or b._chat_pick[0] and b._chat_pick[0] in str(cmd.args)):
                    b._chat_clicked = True
            if b._chat_find != "typed":  # the search's results are read from the app, not waited for in the picture
                await b._settle()
        raise _No(f"Messages did not get as far as sending, so nothing went to {who}.")
    except instant.InstantError as exc:
        raise _No(str(exc)) from None
    finally:
        session.planning = None


async def _run(b, cmd, frame, task: str) -> str:
    """One line through the gate and the app, as a planner's line goes. "" when it ran, else why not."""
    if isinstance(cmd, str):
        cmd = next(c for c in LineParser(width=frame.width, height=frame.height).feed(cmd + "\n") if isinstance(c, Command))
    b.task = task
    if b._stopping():  # the user's own input, or Stop: nothing more is pressed
        return "stopped"
    before = len(b.timings)
    now = b.clock.now()
    await b._dispatch(cmd, ActionTiming(1, before + 1, cmd.raw, frame.t, now, now, now, now), frame)
    if len(b.timings) <= before:
        return "stopped"
    extra = b.timings[-1].extra
    if str(extra.get("error") or "").startswith("stale_target"):
        b.interrupted.clear()
        return "stale"
    if extra.get("verdict") == "deny":
        return "deny"
    return "stopped" if extra.get("error") or extra.get("skipped") or b.killswitch.stopped else ""


def answered(session, text: str) -> tuple[str, sharing.Share | None, str]:
    """(the request again with the right name, the page to share, its message) when `text` answers "Who do you mean?"."""
    asked, session.name_ask = session.name_ask, None
    if asked is None or session.clock.now() - asked.at > heard_names.ASK_S or not (name := heard_names.answer(asked, text)):
        return "", None, ""
    if asked.names and name in asked.names:
        session.heard_names.learn(asked.heard, name)
    else:
        session.heard_names.pending = time.monotonic(), asked.heard  # learned once somebody of that name is found
    if asked.share is not None:
        return f"Send a message to {name}", replace(asked.share, who=name, it=False, vague=False), asked.body
    return asked.task.replace(asked.heard, name), None, ""
