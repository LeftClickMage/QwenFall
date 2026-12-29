"""Carrying out chores.py: timers, reminders, the calendar, dark mode and ejecting a card. No model, no screen.

Timers live in this process (the app starts it and keeps it running) and are written down in the data folder, so one
outlives a restart. Reminders go into macOS's Reminders and dark mode into System Events by AppleScript, which makes
macOS ask the user's permission the first time; the calendar is read by the app (EventKit), which asks in the same way.
A refusal is said as a plain sentence. A card or drive is ejected by macOS's diskutil, never by force.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import time
import uuid
import weakref
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path

from .. import cards, chores, files, shortcuts
from ..platforms import resolve_platform
from ..wordings import without_ums
from . import point_asks

ASK_S = 75.0  # macOS's question about permission waits for the user
SOUND = "/System/Library/Sounds/Glass.aiff"
STALE_S = 12 * 3600  # a timer that ran out longer ago than this, while the app was off, is dropped


class _No(Exception):
    """Why nothing was done, said to the user as it is."""


def _run(command: list[str], timeout: float = ASK_S) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


# ---- timers -----------------------------------------------------------------------------------------------------------

_timers: dict[str, dict] = {}  # id -> {due (epoch), seconds, name, file}
_waits: dict[str, asyncio.Task] = {}
_sessions: weakref.WeakSet = weakref.WeakSet()  # who hears a ring


def arrived(session) -> None:
    """An app connected: it hears what rings from now on, also the timers that were set before a restart."""
    if session.local:
        return
    _sessions.add(session)
    if not (file := _file(session)):
        return
    with suppress(OSError, ValueError, TypeError, KeyError):
        for t in json.loads(Path(file).read_text()):
            if t["id"] not in _timers and t["due"] > time.time() - STALE_S:
                _timers[t["id"]] = {"due": float(t["due"]), "seconds": int(t["seconds"]), "name": str(t["name"]), "file": file}
    for key in list(_timers):
        _arm(key)


def _file(session) -> str:
    return str(Path(session.cfg.data_dir).expanduser() / "timers.json") if session.cfg.data_dir else ""


def _keep(file: str) -> None:
    if not file:
        return
    rows = [{"id": k, "due": t["due"], "seconds": t["seconds"], "name": t["name"]} for k, t in _timers.items() if t["file"] == file]
    with suppress(OSError):
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        Path(file).write_text(json.dumps(rows))


def _arm(key: str) -> None:
    if (wait := _waits.get(key)) is None or wait.done() or wait.get_loop() is not asyncio.get_running_loop():
        _waits[key] = asyncio.create_task(_wait(key))


async def _wait(key: str) -> None:
    while (t := _timers.get(key)) and (left := t["due"] - time.time()) > 0:
        await asyncio.sleep(min(left, 1.0))  # by the clock on the wall: a Mac that slept rings when it wakes
    if t := _timers.pop(key, None):
        _keep(t["file"])
        _waits.pop(key, None)
        await ring(t)


async def ring(t: dict) -> None:
    said = "Time to wake up" if t["name"] == "wake up" else f"Time's up: your {_called(t)} is done"
    for s in list(_sessions):
        with suppress(Exception):
            await s.emit("say", text=said)
    if sys.platform != "darwin":
        return
    with suppress(Exception):
        await asyncio.to_thread(_run, ["/usr/bin/osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Tantis"', "-e", "end run", said], 10)
    with suppress(Exception):
        for _ in range(3):
            await asyncio.to_thread(_run, ["/usr/bin/afplay", SOUND], 10)


def span(seconds: float) -> str:
    """ "1 hour 5 minutes", "40 seconds"."""
    s = max(1, round(seconds))
    parts = [(s // 3600, "hour"), (s % 3600 // 60, "minute"), (s % 60 if s < 3600 else 0, "second")]
    return " ".join(f"{n} {unit}{'s' if n != 1 else ''}" for n, unit in parts if n)


def _called(t: dict) -> str:
    """ "10 minute timer", "pasta timer"."""
    if t["name"]:
        return f"{t['name']} timer"
    return f"{span(t['seconds']).replace('hours', 'hour').replace('minutes', 'minute').replace('seconds', 'second')} timer"


def set_timer(session, seconds: int, name: str) -> str:
    key = uuid.uuid4().hex[:12]
    _timers[key] = {"due": time.time() + seconds, "seconds": seconds, "name": name, "file": _file(session)}
    _sessions.add(session)
    _keep(_timers[key]["file"])
    _arm(key)
    return f"Timer set for {span(seconds)}" + (f": {name}" if name else "")


def time_left() -> str:
    rows = sorted(_timers.values(), key=lambda t: t["due"])
    if not rows:
        return "No timer is running."
    return "; ".join(f"{span(t['due'] - time.time())} left on the {_called(t)}" for t in rows)


def cancel(seconds: int, name: str, every: bool) -> str:
    hits = [k for k, t in _timers.items() if (not seconds or t["seconds"] == seconds) and (not name or name.lower() == t["name"].lower())]
    if not hits:
        return f"There is no such timer. {time_left()}"
    if len(hits) > 1 and not every:
        raise _No(f"There are {len(hits)} timers: {time_left()}. Say which one, or cancel all timers.")
    gone = [_timers.pop(k) for k in hits]
    for k in hits:
        if wait := _waits.pop(k, None):
            wait.cancel()
    for file in {t["file"] for t in gone}:
        _keep(file)
    return f"Cancelled the {_called(gone[0])}" if len(gone) == 1 else f"Cancelled {len(gone)} timers"


# ---- Reminders and dark mode ------------------------------------------------------------------------------------------

_NEW_REMINDER = """on run argv
  set t to item 1 of argv
  if (count of argv) > 1 then
    set d to current date
    set day of d to 1
    set year of d to (item 2 of argv as integer)
    set month of d to (item 3 of argv as integer)
    set day of d to (item 4 of argv as integer)
    set time of d to ((item 5 of argv as integer) * 3600 + (item 6 of argv as integer) * 60)
    tell application "Reminders" to make new reminder with properties {name:t, remind me date:d}
  else
    tell application "Reminders" to make new reminder with properties {name:t}
  end if
end run"""


def _script(app: str, source: str, *args: str) -> str:
    try:
        done = _run(["/usr/bin/osascript", "-e", source, *args])
    except subprocess.TimeoutExpired:
        raise _No(f"{app} did not answer. If macOS asked for permission, allow it and ask again.") from None
    if done.returncode:
        if "-1743" in done.stderr or "not allowed" in done.stderr.lower() or "not authorized" in done.stderr.lower():
            raise _No(f"macOS does not let me use {app}. You can allow it in System Settings, under Privacy & Security, then Automation.")
        raise _No(f"{app} did not take that, so nothing changed.")
    return done.stdout.strip()


def moment(when: datetime, now: datetime | None = None) -> str:
    """ "today at 5:00 PM", "tomorrow at 9:00 AM", "Friday 1 January at 3:00 PM"."""
    now = now or datetime.now()
    day = "today" if when.date() == now.date() else "tomorrow" if when.date() == (now + timedelta(days=1)).date() else f"{when:%A} {when.day} {when:%B}"
    return f"{day} at {when.hour % 12 or 12}:{when.minute:02d} {'AM' if when.hour < 12 else 'PM'}"


def remind(title: str, when: datetime | None) -> str:
    args = [title] + ([str(x) for x in (when.year, when.month, when.day, when.hour, when.minute)] if when else [])
    _script("Reminders", _NEW_REMINDER, *args)
    return f"Reminder set for {moment(when)}: {title}" if when else f"Added to Reminders: {title}"


def is_dark() -> bool:
    """Read from the settings, which asks nobody's permission: the key is there only in dark mode."""
    return _run(["/usr/bin/defaults", "read", "-g", "AppleInterfaceStyle"], 5).stdout.strip() == "Dark"


def appearance(want: str) -> str:
    now = is_dark()
    dark = not now if want == "toggle" else want == "on"
    if dark == now:
        return f"{'Dark' if dark else 'Light'} mode is on already."
    _script("System Events", f'tell application "System Events" to tell appearance preferences to set dark mode to {str(dark).lower()}')
    return f"{'Dark' if dark else 'Light'} mode is on."


# ---- the calendar -----------------------------------------------------------------------------------------------------


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


async def calendar(session, which: str, now: datetime | None = None) -> str:
    now = now or datetime.now()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = {"today": (midnight, midnight + timedelta(days=1)), "tomorrow": (midnight + timedelta(days=1), midnight + timedelta(days=2)), "next": (now, now + timedelta(days=14))}[which]
    key = "cal_" + uuid.uuid4().hex
    reply = await session.request(key, "calendar.query", ASK_S, query_id=key, start=start.timestamp(), end=end.timestamp())
    if not reply:
        raise _No("The calendar did not answer. If macOS asked for permission, allow it and ask again.")
    if reply.get("status") == "denied":
        raise _No("macOS does not let me read your calendar. You can allow it in System Settings, under Privacy & Security, then Calendars.")
    if reply.get("status") != "ok":
        raise _No("I could not read the calendar.")
    rows = sorted(
        ((datetime.fromtimestamp(e["start"]), datetime.fromtimestamp(e["end"]), " ".join(str(e.get("title") or "Untitled").split()), bool(e.get("all_day"))) for e in reply.get("events") or []),
        key=lambda r: (not r[3], r[0]),
    )
    if which == "next":
        ahead = sorted((r for r in rows if not r[3] and r[0] > now), key=lambda r: r[0])
        if not ahead:
            return "Nothing is in your calendar in the next two weeks."
        when, _, title, _ = ahead[0]
        return f"Next: {title}, {moment(when, now)}"
    if not rows:
        return f"Nothing is in your calendar {which}."
    lines = [f"{title} (all day)" if all_day else f"{_clock(a)} to {_clock(b)}: {title}" for a, b, title, all_day in rows]
    more = f"; and {len(lines) - 8} more" if len(lines) > 8 else ""
    return f"{which.capitalize()}: " + "; ".join(lines[:8]) + more


# ---- a card or a drive ------------------------------------------------------------------------------------------------

EJECT_S = 60.0  # what is still to be written goes to the disk first


def _quoted(names: list[str]) -> str:
    names = [f"\u201c{n}\u201d" for n in names]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def there_is(c: chores.Chore) -> bool:
    return any(d.name.lower() == c.name.lower() if c.value == "named" else c.value == "any" or d.card == (c.value == "card") for d in cards.disks())


def _meant(c: chores.Chore) -> list[cards.Disk]:
    found = cards.disks()
    if c.value == "named":
        found = [d for d in found if d.name.lower() == c.name.lower()]
    kind = {"card": "SD card", "drive": "USB or external drive"}.get(c.value, "card or drive")
    if not found:
        raise _No(f"I see no {kind} on this Mac, so there is nothing to eject.")
    if c.value in ("any", "named") or c.all:
        fits = [d for d in found if c.value in ("any", "named") or d.card == (c.value == "card")]
        if not fits:
            raise _No(f"I see no {kind} on this Mac, only {_quoted([d.name for d in found])}.")
        if len(fits) > 1 and not c.all:
            raise _No(f"There are {len(fits)} of them: {_quoted([d.name for d in fits])}. Say which one, or eject all of them.")
        return fits
    if not any(d.card == (c.value == "card") or d.outside for d in found):
        raise _No(f"I see no {kind} on this Mac, only {_quoted([d.name for d in found])}.")
    try:
        return [cards.choose(found, c.name if c.value == "drive" else re.sub(r"\b(?:(?:sd|memory)\s+)?cards?\b", "SD card", c.name, flags=re.I))]
    except cards.CardError as why:
        raise _No(str(why)) from None


def _held_by(told: str) -> str:
    """The program that macOS names: "Unmount was dissented by PID 510 (/Applications/Preview.app/Contents/MacOS/Preview)"."""
    if not (m := re.search(r"dissented by PID \d+ \((/[^)\n]+)\)", told)):
        return ""
    app = re.findall(r"/([^/]+)\.app/", m[1])
    return app[0] if app else ""  # "mds" or "sleep" says nothing to the user


def eject(c: chores.Chore) -> str:
    disks = _meant(c)
    out, kept = [], []
    for d in disks:
        if out and not os.path.ismount(d.path):  # a second part of a disk that has just gone
            out.append(d.name)
            continue
        try:
            done = _run(["/usr/sbin/diskutil", "eject", str(d.path)], EJECT_S)
        except subprocess.TimeoutExpired:
            kept.append(f"\u201c{d.name}\u201d is still busy. Leave it in, and ask again in a minute.")
            continue
        if done.returncode == 0 and not os.path.ismount(d.path):
            out.append(d.name)
            continue
        by = _held_by(done.stdout + done.stderr)
        kept.append(
            f"\u201c{d.name}\u201d is in use{f' by {by}' if by else ''}, so I left it in. Close what you have open from it, and ask again."
            if "dissented" in done.stdout + done.stderr or "could not be unmounted" in done.stdout + done.stderr
            else f"macOS did not eject \u201c{d.name}\u201d. Leave it in, and try the eject button beside it in Finder."
        )
    said = f"Ejected {_quoted(out)}. You can take {'it' if len(out) == 1 else 'them'} out now." if out else ""
    if kept:
        raise _No(" ".join([said, *kept]).strip())
    return said


# ---- from the request to the answer -----------------------------------------------------------------------------------


def wanted(session, text: str, mode: str) -> chores.Chore | None:
    """The chore that `text` asks for, when it can be carried out here: on a Mac, asked of the app."""
    chore = chores.asked(text)
    if chore is not None and chore.kind == "told":
        return chore  # nothing is read or changed for it, so wherever Tantis runs
    if chore is None and resolve_platform(session.platform) == "macos":
        front = session.state.get("frontmost_app")
        front = front if isinstance(front, str) else None
        # "How do I make a new folder in Finder?": there the places are marked, one after the other (point_session.py).
        shown = mode != "guide" and "point" in session.capabilities and (ask := point_asks.asks(text, front)) is not None and ask.how and ask.sure
        if (got := shortcuts.asked(text)) and (got[2] or not shown) and (keys := shortcuts.answer(text, front)):
            return chores.Chore("told", value=keys)
    if mode == "guide" or session.local or resolve_platform(session.platform) != "macos":
        return None
    if chore is None and not session.target_app and session.has_files() and files.listing(without_ums(text)) is not None:
        return chores.Chore("folder", value=text)
    if chore is None:
        return None
    if chore.kind in ("left", "cancel") and not _timers:
        return None  # another app's timer, or a video's: the model sees which
    if chore.kind in ("remind", "dark", "calendar", "eject") and session.target_app:
        return None  # Private mode keeps to the shared app
    if chore.kind == "calendar" and "calendar" not in session.capabilities:
        return None  # an app that cannot read it
    if chore.kind == "eject" and (chore.value == "named" or not chore.sure) and not there_is(chore):
        return None  # "eject the tape": no disk of that name; "remove the card": a web page's
    return chore


def start(session, text: str, chore: chores.Chore, mode: str | None = None, user: bool = False):
    session.mode = mode or session.mode
    t = session.tasks.add(text, activate=True)
    if user:
        session.user_tasks.add(t.id)
    session.stopped.discard(t.id)
    session.current = t.id
    session.job = asyncio.create_task(run(session, t, chore))
    return session.describe(t)


_DOING = {"timer": "Setting a timer", "left": "Checking the timer", "cancel": "Cancelling the timer", "remind": "Adding a reminder", "calendar": "Reading your calendar", "dark": "Changing the appearance", "told": "Working it out", "folder": "Looking into the folder", "eject": "Ejecting"}


def _in_the_folder(text: str) -> str:
    try:
        return files.Files().told(*files.listing(without_ums(text)))
    except files.FilesError as exc:
        raise _No(str(exc)) from None


def _would(c: chores.Chore) -> str:
    if c.kind == "timer":
        return f"Would set a timer for {span(c.seconds)}"
    if c.kind == "remind":
        return f"Would add a reminder for {moment(c.when)}: {c.name}" if c.when else f"Would add a reminder: {c.name}"
    if c.kind == "dark":
        return f"Would {'toggle dark mode' if c.value == 'toggle' else 'turn dark mode ' + c.value}"
    if c.kind == "eject":
        return f"Would eject {_quoted([d.name for d in _meant(c)])}"
    return "Would cancel the timer"


async def run(session, t, c: chores.Chore):
    summary = None
    session.activity = session.stage_doing = _DOING[c.kind]
    try:
        await session.publish_tasks()
        await session.label(session.activity)
        if session.mode == "dry-run" and c.kind in ("timer", "cancel", "remind", "dark", "eject"):
            summary = await asyncio.to_thread(_would, c)
        elif c.kind == "told":
            summary = c.value
        elif c.kind == "folder":
            summary = await asyncio.to_thread(_in_the_folder, c.value)
        elif c.kind == "timer":
            summary = set_timer(session, c.seconds, c.name)
        elif c.kind == "left":
            summary = time_left()
        elif c.kind == "cancel":
            summary = cancel(c.seconds, c.name, c.all)
        elif c.kind == "remind":
            summary = await asyncio.to_thread(remind, c.name, c.when)
        elif c.kind == "dark":
            summary = await asyncio.to_thread(appearance, c.value)
        elif c.kind == "eject":
            summary = await asyncio.to_thread(eject, c)
        else:
            summary = await calendar(session, c.value)
        session.tasks.note(summary, t.id)
        await session.emit("say", text=summary)
    except _No as why:
        session.stopped.add(t.id)
        session.tasks.note(str(why), t.id)
        await session.emit("error", code="instant", message=str(why))
        await session.emit("say", text=str(why))
    except asyncio.CancelledError:
        await session._cancelled_job(t)
        raise
    except Exception as exc:
        await session.task_crashed(t, exc)
    session.tasks.done(t.id)
    session.current = None
    await session.publish_tasks(t.id, None, summary)
    await session.label("Listening")
