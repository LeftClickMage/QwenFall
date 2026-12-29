""" "Next song", "go back a song", "pause the music": Music or Spotify, told by AppleScript (28 December).

Only a player that is running is asked, so nothing is started. Next, previous and pause go to one that plays, play to
one that is paused; with none of them in that state the request goes on as before (a video in a browser, say).
"""

from __future__ import annotations

import asyncio
import re
import subprocess
import sys

from . import small_asks

PLAYERS = ("Spotify", "Music")
_APP = r"(?:\s+(?:on|in)\s+(?P<app>spotify|(?:apple\s+)?music))?"
_SONG = r"(?:song|track)"
_THIS = r"(?:(?:this|the|that|my)\s+)?"
_SAID = {
    "next track": rf"(?:skip|next)\s+{_THIS}{_SONG}|skip\s+to\s+the\s+next\s+{_SONG}|(?:(?:play|go\s+to)\s+)?(?:the\s+)?next\s+{_SONG}",
    "previous track": rf"(?:(?:play|go\s+(?:back\s+)?to)\s+)?(?:the\s+)?previous\s+{_SONG}|go\s+back\s+(?:a|one)\s+{_SONG}",
    "pause": rf"(?:pause|stop)\s+{_THIS}(?:music|{_SONG}|spotify)",
    "play": rf"(?:resume|un-?pause|continue)\s+{_THIS}(?:music|{_SONG}|spotify)",
}  # fmt: skip
_RULES = {want: re.compile(rf"(?:{said}){_APP}", re.I) for want, said in _SAID.items()}
_DONE = {"next track": "Skipped to the next song", "previous track": "Went back a song", "pause": "Paused the music", "play": "Playing the music"}


def asked(text: str) -> tuple[str, str] | None:
    """(what to do, the player that is named or ""), when that is all that is asked."""
    said = " ".join(text.strip(" .!?").split())
    said = re.sub(r"^(?:(?:please|hey|ok|okay|can\s+you|could\s+you|will\s+you|would\s+you|just|now)[\s,]+)+|[\s,]+(?:please|for\s+me|now)$", "", said, flags=re.I)
    for want, rx in _RULES.items():
        if m := rx.fullmatch(said):
            app = (m["app"] or "").lower()
            if not app and re.search(r"\bspotify\b", said, re.I):
                app = "spotify"
            return want, "Spotify" if app == "spotify" else "Music" if app else ""
    if (want := small_asks.kind(text)) in small_asks.MUSIC:
        named = re.search(r"\b(?:(spotify)|apple\s+music|(?:on|in)\s+music)\b", text, re.I)
        return want, "Spotify" if named and named[1] else "Music" if named else ""
    return None


def _script(line: str, run) -> str:
    try:
        done = run(["/usr/bin/osascript", "-e", line], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if not done.returncode else ""


def running(name: str, run=subprocess.run) -> bool:
    return run(["/usr/bin/pgrep", "-x", name], capture_output=True).returncode == 0


def ready(want: str, named: str = "", run=subprocess.run) -> bool:
    """Whether a player is there that this is for: one that plays, or for "play" one that is paused."""
    need = "paused" if want == "play" else "playing"
    return any(running(n, run) and _script(f'tell application "{n}" to get player state as text', run) == need for n in ((named,) if named else PLAYERS))


def change(want: str, named: str = "", run=subprocess.run) -> str:
    """What was done; "" when no player is in a state for it."""
    need = "paused" if want == "play" else "playing"
    for name in (named,) if named else PLAYERS:
        if running(name, run) and _script(f'tell application "{name}" to get player state as text', run) == need:
            _script(f'tell application "{name}" to {want}', run)
            return _DONE[want]
    return ""


async def or_plan(session, b, t, want: tuple[str, str], ahead):
    """Ask the player; when none is there for it, the request is planned as it always was."""
    done = ""
    try:
        await session.publish_tasks()
        if sys.platform == "darwin" and not session.local:
            done = await asyncio.to_thread(change, *want)
    except asyncio.CancelledError:
        await session._cancelled_job(t)
        raise
    except Exception:
        done = ""
    if not done:
        await session.label("Thinking")
        return await session.plan(b, t, None, ahead)
    if ahead is not None:
        ahead.cancel()
    session.tasks.note(f"instant: {done}", t.id)
    session.tasks.done(t.id)
    session.current = None
    await session.publish_tasks(t.id, None, done)
    await session.label("Listening")
