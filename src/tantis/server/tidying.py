"""Which tabs a task has opened to find something out, and what becomes of them (untab.py closes them).

  tabs_after(...)  "close": pages it only reads for an answer or a document; "keep": the user may go on with them, and is told;
                   "": the page itself is what was asked for, or it is no research
  Trail            where the user was, and the pages since
  Tidying          mixed into Session: `begin_trail`, `tidy_tabs`, `with_tabs`
"""

from __future__ import annotations

import asyncio
import re
import sys
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

from .. import fronting, untab
from ..about_page import page_about
from ..brain import lookup_asks
from ..brain.answers import is_question
from ..brain.prompt import carries
from ..brain.sources import wants_several
from ..brain.steps import asks_the_web, researched, then_a_video
from ..instant import is_browser
from ..open_links import instant_link
from ..platforms import resolve_platform
from ..websites import is_results

SHOWN = 160  # letters of a summary
_OPENS = re.compile(r"^\W*(?:(?:hey|ok|okay|please|can you|could you|would you|will you|i want you to|just)[\s,]+)*(?:open|pull\s+up|bring\s+up|launch|load|show\s+me)\b", re.I)
_TELLS = re.compile(r"\b(?:tell|give|let)\s+me\b|\b(?:find\s+out|figure\s+out|summar(?:y|i[sz]e)|explain|compare|answer|report\s+back|fact[\s-]?check)\b|\b(?:who|what|when|where|why|which|how|whether)\b", re.I)
_SHOPS = re.compile(r"\b(?:cheap(?:er|est)?|buy|order|purchase|shop(?:ping)?|deals?|for sale|discounts?|coupons?|rentals?|book (?:a|an|me|the))\b|\b(?:flights?|hotels?|tickets?|airbnbs?) (?:to|in|for|from|near)\b", re.I)
_STAY = re.compile(r"\b(?:keep|leave)\b.{0,40}\bopen\b|\b(?:don'?t|do not|without) clos(?:e|ing)\b", re.I)
# A page that waits for a person: to sign in, or to show that they are one.
_WAITS = re.compile(r"^(?:accounts|login|signin|auth|sso|id)\.|/sorry/|captcha|/(?:login|signin|sign-in|log-in)(?:/|$|\?)", re.I)
_DOCUMENT = re.compile(r"^(?:docs\.new|docs\.google\.com|doc\.new)$", re.I)


def tabs_after(task: str, *, paper: bool = False, products: bool = False, document: bool = False) -> str:
    said = " ".join(task.replace("\u2019", "'").split())
    if paper or products:
        kind = "close" if paper or document else "keep"  # the shop's own list, to go on from
    elif lookup_asks.shown(said) or page_about(said) or then_a_video(said) or _OPENS.match(said) or not asks_the_web(said):
        return ""
    elif not (carries(said) or wants_several(said) or researched(said) or is_question(said) or _TELLS.search(said)):
        return ""  # "search for penguins": the results are what they want to see
    else:
        kind = "keep" if _SHOPS.search(said) else "close"
    return "keep" if _STAY.search(said) else kind


def told(n: int, wanted: bool) -> str:
    """The sentence for tabs that are still there."""
    if n <= 0:
        return ""
    if wanted:
        return f"I left {n} tab{'s' * (n > 1)} open in case you still need {'them' if n > 1 else 'it'}."
    return f"{n} tab{'s' * (n > 1)} that I opened for this {'are' if n > 1 else 'is'} still open."


def _host(address: str) -> str:
    with suppress(ValueError):
        return (urlsplit(address).hostname or "").removeprefix("www.")
    return ""


@dataclass
class Page:
    at: float
    browser: str
    addresses: list[str]
    title: str = ""
    theirs: bool = False  # the user has typed while it was in front


@dataclass
class Trail:
    kind: str  # close | keep
    begun: bool = False
    window: fronting.Window | None = None  # where the user was
    address: str = ""
    before: list[int] = field(default_factory=list)
    pages: list[Page] = field(default_factory=list)

    @staticmethod
    def link(cmd) -> str:
        """The web page that this line opens to be read, or "". A new document is no such page."""
        if cmd.verb != "open":
            return ""
        to = instant_link(str(cmd.args.get("text", "")).strip()) or ""
        return to if to.startswith(("http://", "https://")) and not _DOCUMENT.match(_host(to)) else ""

    def opened(self, address: str, browser: str, at: float) -> None:
        self.pages.append(Page(at, browser, [address]))

    def saw(self, address: str, title: str, clicked: Callable[[float], bool]) -> None:
        """The page in front, right after ours was opened: its address once a site has sent the browser on, or once a result was
        clicked. The page the user came from may still be there for a moment, and never counts."""
        if not self.pages or not address.startswith("http") or untab.same_page(address, self.address) or _WAITS.search(address.split("://", 1)[-1]):
            return
        page = self.pages[-1]
        known = any(untab.same_page(address, a) for a in page.addresses)
        first = page.addresses[0]
        if not known and not (_host(address) == _host(first) and not is_results(first) or clicked(page.at)):
            return
        if not known:
            page.addresses.append(address)
        page.title = title or page.title

    def job(self, *, quiet: bool, stay: fronting.Window | None = None) -> dict | None:
        """For untab.py; None when none of them may be closed."""
        ours = [p for p in self.pages if not p.theirs and not (self.address and any(untab.same_page(a, self.address) for a in p.addresses))]
        if not ours or ours[-1] is not self.pages[-1] or len({p.browser for p in ours}) != 1 or not ours[-1].browser:
            return None  # they are at work in the last one, or it is the page that they had open
        was = {"window": asdict(self.window) if self.window else None, "address": self.address, "title": self.window.called if self.window else ""}
        return {
            "browser": ours[-1].browser, "pages": [{"addresses": p.addresses, "title": p.title} for p in ours], "windows": self.before,
            "origin": was, "stay": asdict(stay) if stay else None, "raise": stay is not None, "quiet": quiet,
        }  # fmt: skip


class Tidying:
    """Mixed into Session."""

    trail: Trail | None = None
    tabs_said = ""  # what the end of this task has to say about them
    tidying: asyncio.Task | None = None  # after a stop, while nobody waits for it

    def begin_trail(self, b, task: str, said: str = "") -> None:
        self.trail, self.tabs_said = None, ""
        if sys.platform != "darwin" or self.local or self.mode != "drive" or self.target_app or "ax.query" not in self.capabilities or resolve_platform(self.platform) != "macos" or b.cfg.guide or b.cfg.dry_run:
            return
        goods = getattr(b, "products", None)
        want = dict(paper=getattr(b, "paper", None) is not None, products=goods is not None, document=bool(getattr(goods, "document", False)))
        kind = tabs_after(task, **want)
        if said and said != task and kind == "close" and not any(want.values()) and (_STAY.search(said) or _OPENS.match(said)):
            kind = "keep" if _STAY.search(said) else ""  # the task may be worded anew
        if kind:
            self.trail = Trail(kind)
            b.gathered = self.tidy_tabs

    def _front_window(self) -> fronting.Window | None:
        return next(iter(self.windows_open()), None)

    def _last_act(self, *kinds: str) -> float:
        return next((t for t, verb, _ in reversed(self.acted) if verb in kinds), float("-inf"))

    def _typed_since(self, at: float) -> bool:
        """The user has pressed a key since then; what Tantis typed itself does not count."""
        ago, now = typed_s(), self.clock.now()
        return ago is not None and ago < min(now - at, now - self._last_act("type", "press", "paste", "write", "el_type", "el_press") - 0.5)

    async def before_page(self) -> None:
        """Right before a page is opened: where the user is, and whether they have typed in the page before."""
        trail = self.trail
        if trail.begun:
            if trail.pages and self._typed_since(trail.pages[-1].at + 0.5):
                trail.pages[-1].theirs = True
            return
        trail.begun = True
        open_ = self.windows_open()
        trail.window, trail.before = next(iter(open_), None), [w.id for w in open_]
        if trail.window is not None and is_browser(trail.window.app):
            with suppress(Exception):
                trail.address = await self.page_address() or ""

    def page_opened(self, address: str, browser: str) -> None:
        if self.trail is not None:
            front = self.state.get("frontmost_app")
            self.trail.opened(address, browser or (front if isinstance(front, str) and is_browser(front) else ""), self.clock.now())

    def page_seen(self, address: str) -> None:
        trail = self.trail
        if trail is None or not trail.pages:
            return
        front = self._front_window()
        if front is None or not is_browser(front.app):
            return
        page = trail.pages[-1]
        page.browser = page.browser or front.app
        if front.app == page.browser:
            trail.saw(address, front.called, lambda since: self._last_act("click", "double", "el_press") > since)

    async def tidy_tabs(self, *, quiet: bool = False) -> None:
        """Everything is read. Once for a task; what is left to say about it is in `tabs_said`."""
        trail, self.trail = self.trail, None
        if trail is None or not trail.pages:
            return
        n = len(trail.pages)
        if trail.kind == "keep":
            self.tabs_said = told(n, True)
            return
        if self._typed_since(trail.pages[-1].at + 0.5):
            trail.pages[-1].theirs = True
        front, stay = self._front_window(), None
        if front is not None and is_browser(front.app):
            for page in trail.pages:
                page.browser = page.browser or front.app  # nobody said where it went; its address is compared anyway
        if front is not None and not is_browser(front.app) and not quiet and any(verb == "open" and at >= trail.pages[-1].at and front.app.lower() in line.lower() for at, verb, line in self.acted):
            stay = front  # the note or the document that this went into
        job, closed, left = trail.job(quiet=quiet, stay=stay), 0, n
        if job is not None:
            done = await asyncio.to_thread(untab.change, job)
            closed, left = done["closed"], n - len(job["pages"]) + done["left"]
        if self.telemetry:
            self.telemetry.event("research_tabs", opened=n, closed=closed, left=left, quiet=quiet)
        self.tabs_said = told(left, False)

    def with_tabs(self, words: str | None) -> str | None:
        """A summary with that sentence after it."""
        said, self.tabs_said = self.tabs_said, ""
        if not said:
            return words
        if not words:
            return said
        room = SHOWN - len(said) - 1
        words = words if len(words) <= room else words[: room - 1].rsplit(" ", 1)[0].rstrip(" ,;:.") + "\u2026"
        return words + ("" if words[-1] in ".!?\u2026" else ".") + f" {said}"

    def tidy_later(self, failed: str = "") -> None:
        """The task is over without an answer, and nobody waits for this. After a stop (`failed` is empty) no key is pressed and
        nothing comes forward. Not once another task runs."""
        trail = self.trail
        if trail is None or not trail.pages or trail.kind != "close":
            self.trail = None
            return

        async def later() -> None:
            await asyncio.sleep(0.3)
            if self.trail is not trail:
                return
            if self.current is not None:
                self.trail = None
                return
            with suppress(Exception):
                await self.tidy_tabs(quiet=not failed)
                said, self.tabs_said = self.tabs_said, ""
                if failed and said and self.current is None:
                    await self.emit("say", text=f"{failed.rstrip(' .')}. {said}")

        self.tidying = asyncio.create_task(later())

    async def tidied(self) -> None:
        """Before the next task: tabs that are being closed right now are let go first."""
        if self.tidying is not None and not self.tidying.done():
            await asyncio.wait({self.tidying}, timeout=3)


def typed_s() -> float | None:
    """Seconds since the last key; None when macOS does not say."""
    try:
        import Quartz  # noqa: PLC0415

        return Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateHIDSystemState, Quartz.kCGEventKeyDown)
    except (ImportError, AttributeError):
        return None
