"""Per-run bridge from the streaming planner to an acknowledging client."""

import asyncio
import base64
import math
import re
import sys
import time
import uuid
from contextlib import suppress
from dataclasses import replace
from io import BytesIO

from PIL import Image

from .. import activity, draw, fronting, search_engine
from ..act.executor import ExecResult, Executor
from ..act.keys import normalize_key
from ..act.quartz import DryRunBackend
from ..brain.ahead import same_page
from ..brain.loop import CLICKS, STOPPED_BEFORE_SEND, Brain, same_app
from ..clock import ActionTiming
from ..commands import (
    COORD_VERBS,
    ELEMENT_REF_VERBS,
    ELEMENT_VERBS,
    GUIDE_VERBS,
    MUTATING,
    VERBS,
    Command,
    describe_command,
    parse_line,
    quote,
)
from ..elements import _clean_text
from ..engines import typed_open
from ..instant import InstantError, is_browser
from ..placing import PlacingError
from ..platforms import resolve_platform
from ..safety.gate import MODIFIER_KEYS, SafetyGate, Verdict, _unside
from ..tasks.routines import Recording
from ..websites import google_search, results_address, website
from . import locally


def target(cmd, frame):
    if cmd.verb in ELEMENT_REF_VERBS:
        el = cmd.args["element"]
        return dict(x=el["x"] + el["w"] // 2, y=el["y"] + el["h"] // 2, display=frame.meta.get("display", 0))
    if cmd.verb not in COORD_VERBS:
        return None
    a = cmd.args
    return dict(
        x=a.get("x", a.get("x1")),
        y=a.get("y", a.get("y1")),
        display=frame.meta.get("display", 0),
    )


CLIPBOARD_NOTICE = "I copied a picture to your clipboard. It replaced what you had copied before."


def crop_png(frame, a):
    """`copy X Y W H`: that region of `frame` as a base64 PNG with its size,
    clipped to the frame, or None when nothing of it is inside."""
    try:
        img = Image.open(BytesIO(frame.jpeg))
        box = (max(0, a["x"]), max(0, a["y"]), min(img.width, a["x"] + a["w"]), min(img.height, a["y"] + a["h"]))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return None
        crop = img.crop(box).convert("RGB")
        buf = BytesIO()
        crop.save(buf, "PNG")
    except Exception:
        return None
    return dict(png=base64.b64encode(buf.getvalue()).decode("ascii"), width=crop.width, height=crop.height)


SAME_SPOT_PX = 30  # a stale click picked again this close is the same target
HOVERED_S = 3.0  # what changes under the pointer this long after it went there is its own doing


def stale(cmd, frame, latest, now):
    if cmd.verb in ELEMENT_REF_VERBS:
        return False  # the client re-reads the element itself before acting
    point = target(cmd, frame)
    if not point or latest is frame or now - frame.t <= 1.5:
        return False
    if (frame.width, frame.height, frame.meta.get("display")) != (
        latest.width,
        latest.height,
        latest.meta.get("display"),
    ):
        return True
    if cmd.verb == "scroll" or frame.jpeg == latest.jpeg:
        return False  # a scroll has no target to miss, and a page with videos never holds still
    x, y = point["x"], point["y"]
    u, v = cmd.args.get("x2", x), cmd.args.get("y2", y)
    box = (min(x, u) - 8, min(y, v) - 8, max(x, u) + 9, max(y, v) + 9)

    def pixels(f):
        with Image.open(BytesIO(f.jpeg)) as im:
            return im.crop(box).tobytes()

    return pixels(frame) != pixels(latest)


def moving(cmd, frame, frames, latest) -> bool:
    """Whether the spot was changing already when the model looked, on a page
    that is still there: a video that plays. That it changed again says nothing
    (19 December: four clicks in a row refused on a YouTube page)."""
    point = target(cmd, frame)
    size = (frame.width, frame.height, frame.meta.get("display"))
    before = [f for f in frames if f.seq < frame.seq and (f.width, f.height, f.meta.get("display")) == size][-2:]
    if not point or cmd.verb in ELEMENT_REF_VERBS or len(before) < 2 or latest is None or not same_page(frame, latest):
        return False
    box = (point["x"] - 8, point["y"] - 8, point["x"] + 9, point["y"] + 9)
    seen = []
    for f in (*before, frame):
        with Image.open(BytesIO(f.jpeg)) as im:
            seen.append(im.crop(box).tobytes())
    return seen[0] != seen[1] != seen[2]


def _reported_name(name: str) -> str:
    """A client's held-key name as the gate names it: mouse_left -> mouse,
    ctrl -> control, alt -> option, win -> cmd, rightctrl -> control. A name
    normalize_key does not know stays as sent, lowercased."""
    k = name.strip().lower()
    if k.startswith("mouse"):
        return "mouse"
    return _unside(normalize_key(k) or k)


# Lines that move or use the real pointer in Drive. Typing, shortcuts and
# opening apps leave it to the user.
KEY_VERBS = {"type", "press", "hold"}
# A numbered control (`press #2`) counts as the mouse: one without an
# accessibility action gets a real click.
MOUSE_VERBS = {"move", "click", "double", "drag", "scroll"} | ELEMENT_VERBS


def hands_on(cmd, before) -> bool:
    """Whether `cmd` belongs in Autopilot; `before`: the verbs this task ran.

    The mouse always does. Keys do once they are part of a series of steps
    (open Messages, type, press return). Only writing, such as an essay into
    the field the user is in, does not."""
    if cmd.verb in MOUSE_VERBS or (cmd.verb == "hold" and cmd.args.get("key") == "mouse"):
        return True
    if cmd.verb == "type":
        return any(verb != "type" for verb in before)
    return cmd.verb in KEY_VERBS and bool(before)


class WireGate(SafetyGate):
    def __init__(self, session, decider):
        self.s = session
        cfg = session.cfg
        live = session.mode != "dry-run"
        super().__init__(
            decider,
            live=live,
            confirm=self.ask,
            threshold=cfg.risk_threshold,
            timeout_s=cfg.risk_timeout_s,
            # risk_check = "off" only applies to dry runs. In background and
            # drive mode, sends, deletes, purchases, payments and credentials
            # are always risk-checked, whatever the config file says; they ask
            # first unless the user turned confirmations off in the app.
            mode=cfg.risk_check if not live else "mutating",
            confirmations=getattr(session, "confirmations", True),
            platform=getattr(session, "platform", None),
            fast_path=cfg.risk_fast_path,
        )

        self.held = session.held

    def reported_held(self) -> set[str]:
        """Keys the client says are down (client.state `held`), named as the
        gate names them (mouse_left is the mouse). The Windows and Linux
        clients send ctrl, alt and win, the gate's rules say control, option
        and cmd, so each name goes through normalize_key and loses its side
        (rightctrl is control). A report the gate cannot read counts as every
        modifier held."""
        names = self.s.state.get("held") or []
        if not isinstance(names, list) or not all(isinstance(k, str) for k in names):
            return set(MODIFIER_KEYS)
        return {_reported_name(k) for k in names}

    # The gate's own held set holds only keys it approved; the client
    # reports what is really down. After a desync (a reconnect with cmd
    # still down, the set cleared on Paused or Listening) either can miss a
    # key, so a key either one holds counts: `press delete` under a reported
    # cmd asks like `press cmd+delete`.
    def held_keys(self, held=()):
        return super().held_keys(set(held) | self.reported_held())

    def mouse_held(self, held=()):
        return super().mouse_held(set(held) | self.reported_held())

    async def ask(self, cmd, verdict):
        s = self.s
        if cmd.verb == "quit" and s.quit_said == cmd.args["text"]:
            return True  # the user just said "quit Messages": that is the yes
        if cmd.verb == "press" and s.close_said and s.close_said == cmd.raw:
            return True  # "close this tab", said by the user: the same
        key = uuid.uuid4().hex
        await s.label("Waiting for you")
        # A floor on the target names what the line lands on: `press space
        # (button "Delete selected")`, `press #2 (button "OK" in dialog ...)`.
        target = (
            verdict.reason.removeprefix("target is ")
            if verdict.reason.startswith("target is ")
            else (verdict.reason if verdict.reason.startswith("the focused element") else "")
        )
        what = f"{cmd.raw} ({target})" if target else describe_command(cmd)
        b = getattr(s, "planning", None)
        if cmd.verb == "press" and "return" in cmd.args.get("keys", ()) and getattr(b, "_chat_find", "") == "sent" and b._chat_pick[0]:
            what = f"{what}, which sends it to {b._chat_pick[0]}"  # the name as it is written: it may have been heard wrong
        task = s.tasks.get(s.current) if s.current is not None else None
        s.asking = (key, task.title if task else "")  # a spoken "yes" answers it too (Session.answers_question)
        try:
            approved = await s.request(
                key,
                "confirm.request",
                60,
                confirm_id=key,
                cmd_id=s.cmd_id,
                summary=what + (" (held: " + ", ".join(sorted(self.held)) + ")" if self.held else ""),
                countdown_s=60,
            )
        finally:
            s.asking = None
        await s.label("Working")
        return approved is True

    async def finalize(self, cmd, v):
        v = self.ordered_verdict(cmd, v)
        s = self.s
        await s.emit(
            "computer.safety.finished",
            cmd_id=s.cmd_id,
            outcome="block" if v.action == "deny" else v.action,
            risk=v.risk,
            reason=v.reason,
        )
        if v.action != "deny" and s.asks_autopilot(cmd) and not await self.ask_autopilot():
            s.autopilot_declined = True
            return Verdict("deny", "Autopilot declined", v.risk)
        return await super().finalize(cmd, v)

    async def ask_autopilot(self) -> bool:
        """Once per task, before its first line that is `hands_on`. With a yes
        the client hands mouse and keyboard over until the task ends. It says
        yes by itself, at once or after the delay picked in its settings."""
        s = self.s
        key = uuid.uuid4().hex
        s.front_when_asked = s.state.get("frontmost_app")
        await s.label("Waiting for you")
        answer = await s.request(
            key,
            "confirm.request",
            60,
            confirm_id=key,
            cmd_id=s.cmd_id,
            summary="Enter Autopilot",
            countdown_s=60,
            autopilot=True,
        )
        s.autopilot = answer is True
        await s.label("Working")
        return s.autopilot


class DryRunOnly(ValueError):
    """A scripted (fake:) planner asked to act outside dry-run."""

    MESSAGE = (
        "The Demo model is scripted and runs in dry-run only. "
        "Switch to Dry-run, or pick a real model for Background or Drive."
    )

    def __init__(self, message: str = MESSAGE):
        super().__init__(message)


# How the apps name each keyed vendor (Settings > Models).
VENDOR_NAMES = {
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Gemini",
    "deepseek": "DeepSeek",
    "vercel": "Vercel AI Gateway",
    "typesafe": "Typesafe",
}


class MissingKey(ValueError):
    """The chosen model needs an API key that is not set (code `missing_key`).

    The message leads with "No key for <provider>." so it survives the Mac
    overlay's 40 characters."""

    def __init__(self, vendor: str, env: str):
        self.vendor, self.env = vendor, env
        name = VENDOR_NAMES.get(vendor, vendor)
        super().__init__(f"No key for {name}. Add it in Settings > Models, or set {env}.")


SCRIPTED_VENDORS = {"fake"}


def scripted(spec: str | None) -> bool:
    """True for providers that replay a fixed script instead of looking at the screen."""
    return (spec or "").partition(":")[0].strip().lower() in SCRIPTED_VENDORS


class WireSink(Executor):
    def __init__(self, session, scripted=False):
        super().__init__(DryRunBackend(), session.clock)
        self.s = session
        # Set when a scripted planner drives this sink: its lines never leave dry-run.
        self.scripted = scripted
        self.clipboard_said = False
        # The brain's stop check (SessionBrain sets it): asked again after the
        # last await before a line is posted.
        self.stopping = lambda: False
        # The app this run opened last (SessionBrain sets it), or None.
        self.opened = lambda: None

    def left_the_app(self, cmd) -> bool:
        """The user went to another app during the Autopilot countdown: keys
        meant for the one before would land there. Coming to the app the run
        itself just opened is not that. Clicks have their own stale check."""
        s = self.s
        before, s.front_when_asked = s.front_when_asked, None
        if not before or cmd.verb not in KEY_VERBS:
            return False
        now, opened = s.state.get("frontmost_app"), self.opened()
        return bool(now) and now != before and not (opened and same_app(opened, now))

    to_an_address = False

    def tells(self, cmd) -> None:
        """What this line does goes out with the next label. Not while a stage has a name of its own ("Filling in the form"),
        and not for the lines that take an `open` to its address."""
        s = self.s
        if getattr(getattr(s, "planning", None), "stage_doing", "") or getattr(s, "stage_doing", "") or self.to_an_address:
            return
        front = getattr(s, "state", {}).get("frontmost_app")
        if words := activity.for_command(cmd, self.opened() or (front if isinstance(front, str) else None)):
            s.activity = words

    async def _to_the_front(self, cmd, window):
        """`open "window Candidate Home"`: macOS brings it forward, and the app gets nothing to press."""
        s = self.s
        self.tells(cmd)
        await s.label("Working")
        if self.stopping():
            return ExecResult(cmd, error=STOPPED_BEFORE_SEND)
        try:
            await asyncio.to_thread(fronting.change, window)
        except PlacingError as exc:
            return ExecResult(cmd, error=f"window_not_in_front: {exc}")
        s.acted.append((s.clock.now(), cmd.verb, cmd.raw))
        s.steps.append(cmd.verb)
        return ExecResult(cmd, posted_t=s.clock.now(), opened_app=window.app)

    async def execute(self, cmd, frame):
        trail = getattr(self.s, "trail", None)
        if trail is None or not (link := trail.link(cmd)):
            return await self._execute(cmd, frame)
        await self.s.before_page()  # a page to read: closed again afterwards (tidying.py)
        done = await self._execute(cmd, frame)
        if done.error is None:
            self.s.page_opened(link, str(cmd.args.get("browser") or ""))
        return done

    async def _execute(self, cmd, frame):
        s = self.s
        if self.scripted and not s.scripted_ok(s.mode):
            return ExecResult(cmd, error="dry_run_only")
        if s.mode == "guide" and cmd.verb not in GUIDE_VERBS:
            # The brain refuses these first; this holds even if a caller skips it.
            return ExecResult(cmd, error="guide_mode: Guide never acts")
        if cmd.verb == "say":
            await s.emit("say", text=cmd.args["text"])
        if cmd.verb == "task":
            await s.publish_tasks()
        if s.local:
            s.sent_cmd_id = s.cmd_id  # runs here, in the brain: not withdrawn
            res = await super().execute(cmd, frame)
            if cmd.verb == "scroll" and res.error is None:
                s.last_scroll = (s.clock.now(), cmd.args["dx"], cmd.args["dy"])
            return res
        s.validate_mode(s.mode)
        if locally.searches(s, cmd):
            return ExecResult(cmd, error="the user asked to stay off the web: do not search, say what you know")
        if cmd.verb == "open" and s.mode == "drive" and not s.target_app and (tab := self._as_a_tab(cmd)):
            self.tells(cmd)
            self.to_an_address = True  # its Return goes there
            try:
                for line in tab:
                    done = await self.execute(parse_line(line, width=frame.width, height=frame.height), frame)
                    if done.error:
                        break
            finally:
                self.to_an_address = False
            return replace(done, command=cmd)
        if cmd.verb == "open" and s.mode == "drive" and s.told_windows:
            name = cmd.args["text"]
            says = name.lower().startswith(fronting.OPENS)
            window = fronting.named(name[len(fronting.OPENS) :], s.windows_open()) if says else fronting.titled(name, s.windows_open())
            if window is not None:
                return await self._to_the_front(cmd, window)
        if getattr(s, "told_applying", None) is not None and cmd.verb in ("press", "type") and not self.to_an_address and s.would_send():
            # 25 December: the 4B typed a link into a box of an application and pressed Return after it.
            if cmd.verb == "press" and set(cmd.args.get("keys") or ()) & {"return", "enter"}:
                return ExecResult(cmd, posted_t=s.clock.now())
            if cmd.verb == "type" and str(cmd.args.get("text", "")).endswith(("\n", "\r")):
                cmd = replace(cmd, args={**cmd.args, "text": cmd.args["text"].rstrip("\r\n")})
        newest = s.ring.newest()
        # A thumbnail that plays, a page that keeps moving a little: the
        # spot never stays the same for the seconds a small model thinks.
        # Picked again on a newer picture, it is the target: it goes. The app
        # refuses by its own, wider rule, so its refusals count here too (18
        # December: one click refused ten times over until the task ended).
        point, was = target(cmd, frame), getattr(s, "stale_spot", None)
        again = bool(
            point
            and was
            and frame.seq > was[2]
            and abs(point["x"] - was[0]) <= SAME_SPOT_PX
            and abs(point["y"] - was[1]) <= SAME_SPOT_PX
            and newest is not None
            and (frame.width, frame.height) == (newest.width, newest.height)
        )
        if self.left_the_app(cmd):
            return ExecResult(cmd, error="stale_target")
        # The look with the pointer before a click: a thumbnail starts to play
        # under it, a card opens up. That is no reason to refuse the click.
        if point and cmd.verb in CLICKS and (there := getattr(s, "hovered", None)) is not None:
            again = again or (
                abs(point["x"] - there[0]) <= 2 and abs(point["y"] - there[1]) <= 2 and s.clock.now() - there[2] <= HOVERED_S
                and newest is not None and (frame.width, frame.height) == (newest.width, newest.height)
            )  # fmt: skip
        again = again or s.clock.now() - frame.t > 1.5 and moving(cmd, frame, s.ring.latest(1 << 16), newest)
        if not again and stale(cmd, frame, newest, s.clock.now()):
            s.stale_spot = (point["x"], point["y"], frame.seq) if point else None
            return ExecResult(cmd, error="stale_target")
        s.stale_spot = None
        if s.cmd_id == getattr(s, "used_cmd_id", None):
            # A second line within one step (the look with the pointer before a
            # click, a retry without `ax_only`). The app runs each number once
            # and drops the next one without a word (20 December: no click).
            s.serial += 1
            s.cmd_id = f"c_{s.serial:012d}"
        if cmd.verb == "inspect":
            await s.emit("ink.draw", shape="rect", params=cmd.args, color="#4285ff", ttl_ms=1200)
        item = dict(
            cmd_id=s.cmd_id,
            line=cmd.raw,
            seq=frame.seq,
            frame_seq=frame.seq,
            mode=s.mode,
        )
        if again or cmd.verb == "scroll":
            item["checked"] = True  # picked twice, a video, or nothing to miss: the app does not refuse it
        if point := target(cmd, frame):
            item["target"] = point
        if cmd.verb == "open" and cmd.args.get("browser"):
            item["browser"] = cmd.args["browser"]  # "open youtube.com on Zen"
        if cmd.verb == "copy":
            # The picture is cut from the frame the model looked at, so it is
            # exactly what it asked for and nothing the client did not send.
            image = crop_png(frame, cmd.args)
            if image is None:
                return ExecResult(cmd, error="bad_command: nothing to copy in that region")
            item["image"] = image
        if cmd.verb in ELEMENT_REF_VERBS:
            if cmd.args.get("table") is None:
                return ExecResult(cmd, error="no element table")
            # The client resolves #N in this table and re-reads the element.
            item["element"] = dict(table=cmd.args["table"], n=cmd.args["el"])
            if cmd.args.get("ax_only"):
                # The line took the gate's fast path: no click or keys at the
                # element's centre if AX focus fails (ax_focus_failed).
                item["ax_only"] = True
        decided = s.clock.now()
        self.tells(cmd)
        await s.label("Working")
        if self.stopping():
            # A stop or interrupt landed while the label went out: post nothing.
            return ExecResult(cmd, error=STOPPED_BEFORE_SEND)
        s.sent_cmd_id = s.used_cmd_id = s.cmd_id
        reply = await s.request(s.cmd_id, "computer.commands", 30, cmds=[item])
        if not reply or reply.get("ok") is not True:
            error = (reply or {}).get("error") or "no acknowledgement"
            if point and str(error).split(":")[0] == "stale_target":
                s.stale_spot = (point["x"], point["y"], frame.seq)
            return ExecResult(cmd, error=error)
        if cmd.verb in MUTATING:
            acked = s.clock.now()
            s.acted.append((acked, cmd.verb, cmd.raw))
            s.steps.append(cmd.verb)
            s.action_times.append(
                dict(
                    line=cmd.raw,
                    frame_t=frame.t,
                    decided_t=decided,
                    posted_t=client_to_session(reply.get("at"), s.ring.newest()),
                    acked_t=acked,
                )
            )
        if cmd.verb == "copy" and s.mode != "dry-run" and not self.clipboard_said:
            # The picture replaced whatever the user had copied: say so, once per task.
            self.clipboard_said = True
            await s.emit("say", text=CLIPBOARD_NOTICE)
        if cmd.verb == "scroll":  # "again" / "a little more" repeat it (instant.py)
            s.last_scroll = (s.clock.now(), cmd.args["dx"], cmd.args["dy"])
        at = reply.get("at")
        client_t = (
            float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at) else None
        )
        result = ExecResult(cmd, posted_t=s.clock.now(), posted_client_t=client_t)
        observed = reply.get("observed")
        if cmd.verb == "open" and s.mode == "drive" and isinstance(observed, dict):
            display = observed.get("opened_app")
            if isinstance(display, str) and display.isprintable() and len(display) <= 256:
                result.opened_app = display
        return result


    def _as_a_tab(self, cmd) -> list[str] | None:
        """The keys for a page that goes to the browser in front, when that one has to be typed to (Zen)."""
        front, where = str(self.s.state.get("frontmost_app") or ""), str(cmd.args.get("browser") or "")
        to = cmd.args["text"]
        if not where or where.lower() != front.lower() or to.lower().startswith("mailto:"):
            return None
        return typed_open(front, to if "://" in to else f"https://{to}")


# Client refusals the planner can work around. Nothing was posted for any of
# them, so another turn is safe. A safety denial, a failed post or anything
# unknown still stops the task. So does every refusal in Drive mode, where the
# real pointer and keyboard are in play, except a name that does not exist.
RECOVERY_HINTS = {
    "no_target_app": 'no app is receiving input yet. Write open "App name" for the app you need, or click '
    "inside one of its windows first; system-wide shortcuts such as Spotlight do not work here.",
    "open_not_found": "no app or folder has that name on this computer. Open a website by its address, such as "
    'open "https://www.youtube.com", or search for it with open "https://www.google.com/search?q=its+name".',
    "off_target_app": "this session is limited to one app, so another app or a folder cannot be opened. Do the "
    "task inside the shared app, or tell the user with say what you need them to share.",
    "element_disabled": "that element is disabled right now. Look at the screenshot for what must happen first.",
    "off_target_element": "that element is not in the app you are working in. Use the elements listed this turn.",
    "background_focus": "focusing that element would bring its app to the front, which Background mode never "
    "does. Click it by its position, or type into it with type #N; if it really needs focus, say so with say "
    "and ask the user to switch to Drive mode.",
}
MAX_RECOVERIES = 2  # refusals in a row before the task stops
FOCUS_REPORT_LAG_S = 1.2  # a client.state this long after a focus move reflects it
FOCUS_QUIET_S = 0.5  # the client looks this often and reports only what changed: silence for one look more says the same


def _cmd_serial(cmd_id) -> int:
    """c_000000000012 -> 12; 0 for anything else (no command run yet)."""
    if isinstance(cmd_id, str) and cmd_id.startswith("c_") and cmd_id[2:].isdigit() and len(cmd_id) <= 24:
        return int(cmd_id[2:])
    return 0


def recoverable(error, mode):
    """The planner hint for a client refusal it may recover from, else None."""
    if not isinstance(error, str):
        return None
    code = error.split(":")[0].strip()
    if mode not in ("background", "dry-run") and not (mode == "drive" and code == "open_not_found"):
        return None
    return RECOVERY_HINTS.get(code)


def client_to_session(at, frame):
    """A client-clock time on the session clock, offset by the newest frame
    (its client timestamp vs when it reached the brain; on loopback the
    upload time, a few ms, is the error). None without both."""
    client_ts = frame.meta.get("client_ts") if frame is not None else None
    if not isinstance(at, (int, float)) or not isinstance(client_ts, (int, float)):
        return None
    return at + (frame.t - client_ts)


_POINTS = re.compile(r"\b(?:this|that|these|those|here|cursor|pointer|mouse|pointing)\b", re.I)


class SessionBrain(Brain):
    recording: Recording | None = None
    _recoveries = 0
    stops_on_refused_line = False  # _dispatch below stops or recovers on each line
    _direct = False  # raw(): lines without a planner, which reads no feedback
    _stood_in = 0  # the turn in which something else was opened for a name that does not exist
    _left_out = False  # ... and a later line of that turn was left out

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._searched: set[str] = set()  # names already looked up in Spotlight
        if isinstance(self.executor, WireSink):
            self.executor.stopping = self._stopping
            self.executor.opened = lambda: self._opened

    def _unread(self, line):
        # The command word only: the rest can quote the screen or the user.
        verb = line.raw.split(" ", 1)[0].lower()
        print(f"line not understood: {verb if verb in VERBS else 'other'}", file=sys.stderr, flush=True)

    def frontmost_app(self):
        """The client's last report (client.state); None in Private mode when
        another app is in front, or before the first report."""
        name = self.executor.s.state.get("frontmost_app")
        return name if isinstance(name, str) else None

    def _cursor_px(self, frame):
        """Where the user points while saying "this" or "here": the pictures
        do not show the pointer. Only for the first turn, before anything moved it."""
        if self._ran or self._turn_no > 1 or not _POINTS.search(self.task):
            return None
        return self.executor.s.pointer_px(frame)

    def notes_app(self):
        """The target app when the session has one (input goes only there),
        else the app the client reports in front."""
        return self.executor.s.target_app or self.frontmost_app()

    def _note_focus_moved(self):
        # Kept on the session, not this brain: each task (and each Insert)
        # gets a new brain, and the client's report may predate any of them.
        super()._note_focus_moved()
        s = self.executor.s
        s.focus_moved_t = self._focus_moved_t
        s.focus_moved_serial = s.serial

    def client_focus(self):
        """The focused element of the target app (the frontmost app without
        one) from the client's last client.state `ax_focus`: {role, title,
        context?}, where context is the title and text of the dialog around
        it. Untrusted app text, read only by the safety gate.

        None when the report may predate the last line that moved focus.
        `after_cmd` names the last command the client had run when it started
        reading focus; a focus-moving line with a later id makes the report
        stale however recently it arrived (a slow read reports old focus).
        A report without `after_cmd` counts only before any line moved focus.
        Also, a report counts only once it arrived FOCUS_REPORT_LAG_S after
        that line ran."""
        s = self.executor.s
        if getattr(s, "state_t", 0.0) < getattr(s, "focus_moved_t", 0.0) + FOCUS_REPORT_LAG_S:
            return None
        return self._reported_focus()

    def resting_focus(self):
        """`client_focus`, or a report that came sooner when nothing new followed
        it until FOCUS_QUIET_S after that: the client reports only changes. 26
        December, the box for a comment: its one report came within a second of
        the click, so it was passed over, and no other was to come.

        Not for the gate: while a page hangs, the client is silent as well, and
        the old focus would let Return through on "Delete selected"."""
        if time.monotonic() < getattr(self.executor.s, "focus_moved_t", 0.0) + FOCUS_REPORT_LAG_S + FOCUS_QUIET_S:
            return self.client_focus()
        return self._reported_focus()

    def _reported_focus(self):
        s = self.executor.s
        f = s.state.get("ax_focus")
        if not isinstance(f, dict):
            return None
        after = _cmd_serial(f.get("after_cmd"))
        if after < getattr(s, "focus_moved_serial", 0) or after > s.serial:
            # Older than the last focus move, or naming a command this
            # session never sent (c_999999999999): not a report to trust.
            return None
        role, title, context = (_clean_text(f.get(k)) for k in ("role", "title", "context"))
        if not role:
            return None
        el = {"role": role[:64]}
        if title:
            el["title"] = title
        if context:
            el["dialog"] = context
        return el

    async def _hover(self, cmd, frame):
        try:
            return await super()._hover(cmd, frame)
        finally:
            s = self.executor.s
            s.hovered = cmd.args["x"], cmd.args["y"], s.clock.now()
            s.sent_cmd_id = None  # the pointer went there; the line itself is not sent yet

    async def _dispatch(self, cmd, timing, frame, assessment=None, plan=None):
        if cmd.verb == "point" or self.refuses(cmd):
            # Not sent to the client: the pointer lane returns lines, and each
            # one comes back through this method (cmd id, gate, client ack).
            # Guide mode refuses acting lines before they get a command id.
            return await Brain._dispatch(self, cmd, timing, frame, assessment, plan)
        s = self.executor.s
        if (self.interrupted.is_set() or self.killswitch.stopped) and not self._releasing:
            self._not_run(cmd)
            if assessment:
                assessment.cancel()
            return
        if self._stood_in == self._turn_no > 0 and (cmd.verb in MUTATING or cmd.verb == "done" and self._left_out):
            # Written for an app that is not there: it would type into the page
            # that opened instead, before the model has seen it.
            self._left_out = True
            self._not_run(cmd)
            if assessment:
                assessment.cancel()
            self.confirmed.append(f"{cmd.as_written} (skipped: look at what opened first)")
            return
        if self.refuses_draw(cmd, timing, assessment):
            return  # over a limit or not drawable on this client: no command id, the run goes on
        if self.skips_past_stroke_limit(cmd, timing, assessment):
            return  # past this turn's mouse-drawing limit: no command id, the run goes on next turn
        if not s.local:
            self.executor.held.keys = list(s.state.get("held", []))
        s.serial += 1
        s.cmd_id = f"c_{s.serial:012d}"
        # Where the line will act, so the overlay can fly there while the gate
        # decides (feedback only: nothing is posted before the gate allows it,
        # and a denied or stopped line never reaches the client).
        preview = target(cmd, frame) if cmd.verb in MUTATING and cmd.verb != "copy" and s.mode != "guide" else None
        cmd_id = s.cmd_id
        if preview:
            await s.emit("computer.safety.started", cmd_id=cmd_id, target=preview, frame_seq=frame.seq)
        else:
            await s.emit("computer.safety.started", cmd_id=cmd_id)
        try:
            await super()._dispatch(cmd, timing, frame, assessment, plan)
        finally:
            if preview and _cmd_serial(s.sent_cmd_id) < _cmd_serial(cmd_id):
                # It showed where it would act but never went out (blocked,
                # declined, stale target, repeat guard, stopped): the client
                # takes the overlay back instead of leaving it on that target.
                with suppress(Exception):
                    await s.emit("computer.safety.finished", cmd_id=cmd_id, withdrawn=True)
        timing.extra["cmd_id"] = s.cmd_id
        await self.report(timing)
        if timing.extra.get("repeat_skipped") or timing.extra.get("skipped"):
            # The repeat guard skipped it, or a stop landed while it was gated
            # and it was never sent: the stop or interrupt already in force
            # decides what happens next.
            return
        error = timing.extra.get("error")
        if error == "open_not_found" and cmd.verb == "open" and await self._open_instead(cmd, timing, frame):
            return
        if error:
            # The code only: what follows it can name an app or quote the line.
            print(f"step failed: {cmd.verb}: {str(error).split(':')[0][:60]}", file=sys.stderr, flush=True)
        if error and cmd.verb in draw.ALL_DRAW_VERBS:
            # A drawing the client could not show (over a password field, too
            # many on screen, drawing paused): the model gets the feedback
            # line, nothing was acted on, the run goes on.
            return
        if error or timing.extra.get("verdict") == "deny":
            self._done_summary = None
            # A previous click may have succeeded. Its screen cannot verify the refused step.
            self._refused_turn = True
            self.interrupt("command rejected")
            if error == "stale_target":
                # Without a word about it, the model made up a reason ("OneDrive
                # is not the frontmost window") and tried other places.
                self.feedback.append(
                    f"{cmd.raw} did not run: the screen moved while you were thinking. Look at the new screenshot; "
                    "if that is still the right place, write the same click again and it will run."
                )
                if not await s.ring.wait_for(lambda f: f.seq > frame.seq, 5):
                    self.killswitch.trigger("no fresh frame")
            elif (hint := recoverable(error, s.mode)) and self._recoveries < MAX_RECOVERIES:
                # The client refused the line and posted nothing: tell the
                # planner why and let it try another way on the next turn.
                self._recoveries += 1
                self.feedback.append(f"{cmd.raw} did not run ({error.split(':')[0]}): {hint}")
            elif error in ("app_not_in_front", "outside_the_app") and self._recoveries < MAX_RECOVERIES:
                # Held back here, before anything was sent; Brain._dispatch said why.
                self._recoveries += 1
            elif str(error or "").startswith("system_prompt"):
                # The app never answers what macOS asks its user (may this app record the screen), nor clicks past it.
                self.killswitch.trigger("macOS is asking you something, right over that spot. Answer it yourself, then ask me again")
            elif error == "outside_the_app":
                self.killswitch.trigger("I did not find that in the app in front")
            elif error:
                self.killswitch.trigger("a step did not work, so I did not go on")
            else:  # they said no, or the question went away without an answer
                self.killswitch.trigger("I did not get a yes for that step, so I left it")
        elif cmd.verb == "note":
            await s.publish_tasks()
        elif cmd.verb in MUTATING:
            self._recoveries = 0
            if self.recording is not None and timing.extra.get("verdict") in ("allow", "confirm"):
                hit = None
                if cmd.verb in COORD_VERBS:
                    x, y = ("x1", "y1") if cmd.verb == "drag" else ("x", "y")
                    hit = self._hit(cmd.args[x], cmd.args[y])
                self.recording.acknowledge(cmd, hit)

    async def _open_instead(self, cmd, timing, frame) -> bool:
        """No app or folder has this name: open the website it names; else look
        in Spotlight (Drive on a Mac); else search Google. False when none of
        these can be done here, or nothing new is left to try."""
        s = self.executor.s
        name = cmd.args["text"].strip()
        if s.local or s.mode not in ("drive", "background") or (s.target_app and not is_browser(s.target_app)):
            return False
        if site := website(name):
            site = results_address(site, self.task) or site
            return await self._open_link_for(cmd, timing, frame, site, "its website was opened instead")
        if self._direct or s.mode != "drive" or s.target_app:
            return False  # an instant command searches Spotlight itself (Session.run_instant)
        if name.casefold() not in self._searched and resolve_platform(s.platform) == "macos":
            self._searched.add(name.casefold())
            if await self._found_in_spotlight(name):
                self._replace_failure(cmd, timing, "no app by that name: Spotlight opened its first result")
                self._last_dispatch_t = self.clock.now()  # _settle waits for what it opened
                self.feedback.append(
                    f"No app or folder is called {quote(name)}, so it was searched in Spotlight and the first result was "
                    "opened. Look at the new screenshot: if it is what the task needs, go on. If not, press escape and "
                    f'search the web: open "{google_search(name)}"'
                )
                return True
            if self._stopping():
                return True
        front = s.target_app or s.state.get("frontmost_app")
        link = search_engine.theirs(google_search(name), self.task, front if is_browser(front) else "")
        return await self._open_link_for(cmd, timing, frame, link, f"{search_engine.name_of(link)} was searched for it instead")

    async def _open_link_for(self, cmd, timing, frame, link, what) -> bool:
        """Opens `link` in place of the name in `cmd`, gated and sent like any other line."""
        instead = parse_line("open " + quote(link))
        if not isinstance(instead, Command):
            return False
        self._replace_failure(cmd, timing, f"no app by that name: {what}")
        # Its own line of the same reply, with the same clocks.
        again = ActionTiming(
            timing.turn,
            timing.index,
            instead.raw,
            timing.frame_t,
            timing.request_t,
            timing.headers_t,
            timing.line_start_t,
            timing.line_done_t,
        )
        self.feedback.append(f"No app or folder is called {quote(cmd.args['text'].strip())}: {what}.")
        self._stood_in = 0  # this line itself must run
        await self._dispatch(instead, again, frame)
        self._stood_in = self._turn_no
        return True

    def _replace_failure(self, cmd, timing, why) -> None:
        """The refused `open` has been dealt with: it no longer counts as a failed step."""
        timing.extra["instead"] = timing.extra.pop("error")
        if self.feedback and self.feedback[-1].startswith(f"{cmd.as_written} failed"):
            self.feedback.pop()
        if self.confirmed and self.confirmed[-1].startswith(cmd.as_written):
            self.confirmed[-1] = f"{cmd.as_written} ({why})"
        self._stood_in, self._left_out = self._turn_no, False

    async def _found_in_spotlight(self, name) -> bool:
        """True once Spotlight was open and took the name and Return."""
        s = self.executor.s
        helper = s.direct_brain()
        helper.executor.stopping = lambda: helper._stopping() or self._stopping()
        try:
            await s.search_spotlight(helper, name)
        except InstantError:
            return False  # it did not open, so nothing was typed
        ran = [t for t in helper.timings if not t.extra.get("error") and t.extra.get("verdict") != "deny"]
        return len(ran) == 3

    async def report(self, timing):
        c = timing.clocks()
        await self.executor.s.emit(
            "clock.report",
            cmd_id=timing.extra["cmd_id"],
            obs=c["observation"],
            net=c["transport"],
            inf=c["inference"],
            line=c["line"],
            disp=c["dispatch"],
            app=c["app_response"],
            fb=c["feedback"],
        )

    async def report_updates(self):
        """Re-send clocks that gained app response or feedback since."""
        for t in self.timings:
            # A line held back before it got a command id has nothing to report
            # (18 December: "Task failed: KeyError: 'cmd_id'").
            if (
                "cmd_id" in t.extra
                and t.app_response_t is not None
                and t.extra.get("reported")
                != (
                    t.app_response_t,
                    t.feedback_t,
                )
            ):
                await self.report(t)
                t.extra["reported"] = (t.app_response_t, t.feedback_t)

    async def _turn(self, turn):
        result = await super()._turn(turn)
        await self.report_updates()
        return result

    async def run(self, task):
        result = await super().run(task)
        await self.report_updates()
        return result

    async def raw(self, lines, browser=""):
        """`browser`: where an `open` line with a link goes; else the default one."""
        frame = self.ring.newest()
        if not frame or not lines:
            raise ValueError("need a frame and at least one command")
        table = self.elements.for_frame(frame.width, frame.height) if self.elements else None
        commands = [parse_line(line, width=frame.width, height=frame.height, elements=table) for line in lines]
        if any(not isinstance(c, Command) or "\n" in line or "\r" in line for c, line in zip(commands, lines)):
            raise ValueError("invalid command batch")
        if browser:
            commands = [replace(c, args={**c.args, "browser": browser}) if c.verb == "open" else c for c in commands]
        self.task = "Direct commands"
        self._direct = True
        try:
            for i, cmd in enumerate(commands, 1):
                t = self.clock.now()
                await self._dispatch(cmd, ActionTiming(1, i, cmd.raw, frame.t, t, t, t, t), frame)
                last = self.timings[-1].extra
                if self.interrupted.is_set() or last["verdict"] == "deny" and not last.get("soft"):
                    break
        finally:
            # MCP act, Live act and Insert end here, and the caller then goes
            # back to Listening: never leave the mouse button down.
            await self._let_go_bounded("direct commands ended")
        return self.confirmed

    async def _release_after_stalled_move(self):
        """The move back stalled: send `release mouse` without waiting for
        its acknowledgement. The client runs lines in order, so the button
        goes up after the move, where it went down."""
        s = self.executor.s
        frame = self.ring.newest()
        if s.local or frame is None:
            return
        s.serial += 1
        s.cmd_id = f"c_{s.serial:012d}"
        item = dict(cmd_id=s.cmd_id, line="release mouse", seq=frame.seq, frame_seq=frame.seq, mode=s.mode)
        await s.emit("computer.commands", cmds=[item])
