""" "Anything typed up should use Word, and if the user doesn't have Word, use Docs. If the user doesn't have Docs, then finally
use Notes." The owner, 27 December. Where a finished document goes is decided here, for every kind of it.

  choose(app, docs)    the app that is named, else Word, else Google Docs, else Notes
  google_docs(brain)   the hands that fill a new Google Docs document, or None where that cannot be tried

Google Docs is a website, and to have it is to be signed in to Google in the browser that is used: https://docs.new then opens an
empty document, and else a sign-in page. The document goes onto the clipboard as a web page and is pasted with Cmd+V, through
the gate like every key; the user's clipboard is put back. It is pasted into that new document only. A user who types or clicks is
waited for, and then it is tried again; a mouse that only moves does not count (28 December: a summary that was asked for "in
Google Docs" went to Word, because the mouse had moved). Whoever calls has the text in a file or a note besides.
"""

from __future__ import annotations

import asyncio
import html
import re
import sys
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from .. import fronting
from ..act.executor import ExecResult
from ..commands import quote
from ..instant import is_browser
from ..placing import installed

WORD, DOCS, NOTES = "Microsoft Word", "Google Docs", "Notes"
_BUNDLES = {WORD: "com.microsoft.Word", "Pages": "com.apple.iWork.Pages", "TextEdit": "com.apple.TextEdit", NOTES: "com.apple.Notes", DOCS: ""}
_APPS = {
    "word": WORD, "microsoft word": WORD, "pages": "Pages", "apple pages": "Pages", "textedit": "TextEdit", "text edit": "TextEdit",
    "notes": NOTES, "apple notes": NOTES, "google docs": DOCS, "google doc": DOCS,
}  # fmt: skip

NEW_DOCUMENT = "https://docs.new"
FRONT_S = 12.0  # for the browser to come to the front, maybe to start
LOAD_S = 20.0  # for the new document to be there
SIGNED_OUT_S = 4.0  # so long on a sign-in page: Google passes by it on the way to the document of who is signed in
SETTLE_S = 2.5  # the address is there before the page takes keys
PASTE_S = 2.0  # the browser reads the clipboard a moment after the keys
PAUSE_S = 2.0  # so long without a key or a click, and it goes on
WAIT_S = 120.0  # and so long it waits for that, in all
TRIES = 3


@dataclass(frozen=True)
class To:
    name: str  # the app, or Google Docs
    bundle: str
    instead: str = ""  # said when another one was named: " Pages is not on this Mac, ..."

    @property
    def short(self) -> str:
        return self.name.removeprefix("Microsoft ")


def _there(name: str) -> bool:
    have = installed()
    return name.lower() in have or name.lower().removeprefix("microsoft ") in have


def choose(app: str, docs: bool = False) -> To:
    """Where a document goes. An app that is named wins; without one, or without that one, Word, then Google Docs, then Notes.
    `docs`: Google Docs can be tried."""
    asked = " ".join((app or "").split())
    named = "" if asked.lower() in ("", "document", "a document") else asked
    want = _APPS.get(named.lower(), "")
    if want == NOTES or want == DOCS and docs or want not in ("", DOCS) and _there(want):
        return To(want, _BUNDLES[want])
    instead = "" if not named else " I could not use Google Docs here." if want == DOCS else f" {named} is not on this Mac, or cannot be used for it."
    name = WORD if _there(WORD) else DOCS if docs and want != DOCS else NOTES
    return To(name, _BUNDLES[name], instead)


def plain(page: str) -> str:
    """The words of a web page, for what takes no web page from the clipboard."""
    said = re.sub(r"</(?:h\d|div|tr|li|p)>|<br>", "\n", page)
    return html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</t[dh]>", "\t", said))).strip()


class Clipboard:
    """The user's clipboard: kept, used once, put back."""

    def __init__(self, board=None):
        self._board = board

    @property
    def board(self):
        if self._board is None:
            import AppKit  # noqa: PLC0415

            self._board = AppKit.NSPasteboard.generalPasteboard()
        return self._board

    def save(self) -> list[dict]:
        """Everything on it, in every form that it has there."""
        return [{kind: data for kind in item.types() if (data := item.dataForType_(kind)) is not None} for item in self.board.pasteboardItems() or []]

    def put(self, page: str) -> int:
        """A web page onto it; the number of this change."""
        import AppKit  # noqa: PLC0415

        item = AppKit.NSPasteboardItem.alloc().init()
        item.setString_forType_(f'<meta charset="utf-8">{page}', "public.html")
        item.setString_forType_(plain(page), "public.utf8-plain-text")
        item.setString_forType_("", "org.nspasteboard.TransientType")  # clipboard histories leave it out
        self.board.clearContents()
        if not self.board.writeObjects_([item]):
            raise OSError("the clipboard took nothing")
        return self.board.changeCount()

    def restore(self, saved: list[dict], mine: int) -> None:
        """As it was, unless the user has copied something since."""
        import AppKit  # noqa: PLC0415

        if self.board.changeCount() != mine:
            return
        items = []
        for kinds in saved:
            item = AppKit.NSPasteboardItem.alloc().init()
            for kind, data in kinds.items():
                item.setData_forType_(data, kind)
            items.append(item)
        self.board.clearContents()
        if items:
            self.board.writeObjects_(items)


def _document(address: str | None) -> str:
    """The id of the Google Docs document at that address; "" for any other page."""
    u = urlsplit(address or "")
    m = re.match(r"(?:/a/[^/]+)?/document/(?:u/\d+/)?d/([\w-]{10,})(?:/|$)", u.path)
    return m[1] if m and u.scheme == "https" and u.hostname == "docs.google.com" else ""


def _signed_out(address: str | None) -> bool:
    u = urlsplit(address or "")
    host = u.hostname or ""
    return host in ("accounts.google.com", "workspace.google.com") or host.endswith("google.com") and "/about" in u.path


class _No(Exception):
    """Why it is not in Google Docs, said to the user as it is."""


BUSY = "You kept typing or clicking, so it is not in Google Docs."
CHANGED = "The page changed before I could paste, so it is not in Google Docs."
FAILED = "I could not put it into Google Docs."


def google_docs(brain) -> GoogleDocs | None:
    """For a brain that can press keys in the browser in front and read its address. Not in a dry run, in Guide, in Private mode
    or in the background."""
    cfg, s = getattr(brain, "cfg", None), getattr(getattr(brain, "executor", None), "s", None)
    if sys.platform != "darwin" or cfg is None or s is None or cfg.dry_run or cfg.guide or getattr(brain, "page_address", None) is None:
        return None
    if s.mode != "drive" or s.target_app or s.local:
        return None
    front = brain.frontmost_app()
    browser = front if is_browser(front) else default_browser()
    return GoogleDocs(brain, browser) if browser else None


def default_browser() -> str:
    """The name of the browser that opens links, as macOS says it of a running app; "" when there is none that is known."""
    try:
        import AppKit  # noqa: PLC0415

        space = AppKit.NSWorkspace.sharedWorkspace()
        url = space.URLForApplicationToOpenURL_(AppKit.NSURL.URLWithString_(NEW_DOCUMENT))
        if url is None:
            return ""
        bundle = AppKit.NSBundle.bundleWithURL_(url)
        runs = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle.bundleIdentifier()) if bundle else []
        name = str(runs[0].localizedName() if runs else AppKit.NSFileManager.defaultManager().displayNameAtPath_(url.path())).removesuffix(".app")
    except (ImportError, AttributeError):
        return ""
    return name if is_browser(name) else ""


def asked_for_docs(app: str) -> bool:
    return _APPS.get(" ".join((app or "").lower().split())) == DOCS


class GoogleDocs:
    clipboard = Clipboard()

    def __init__(self, brain, browser: str):
        self.brain, self.browser, self.url = brain, browser, ""

    async def fill(self, page: str, stopping) -> str:
        """`page`, a web page, into a new document; "" when it is there, else why not."""
        b = self.brain
        task, direct = getattr(b, "task", ""), getattr(b, "_direct", False)  # `raw` sets both, maybe in the middle of a task
        try:
            await self._fill(page, stopping)
            return ""
        except _No as why:
            return str(why)
        except Exception as exc:  # noqa: BLE001 (the text is in a file, and the reply says so)
            print(f"google docs: {type(exc).__name__}", file=sys.stderr, flush=True)
            return FAILED
        finally:
            b.task, b._direct = task, direct
            await b._hands_off()

    async def _fill(self, page: str, stopping) -> None:
        until, document, why = time.monotonic() + WAIT_S, "", FAILED
        for _ in range(TRIES):
            try:
                await self._pause(until, stopping)
                await self._to_front(stopping)
                if document:  # it is there and empty: its own address again, which also puts the keys back into the text
                    opened = await self._line(f"open {quote(self.url)}", self.browser)
                    await self._loaded(lambda d, document=document: d == document, opened, stopping)
                else:
                    before = _document(await self._address())  # a document that is open already is never the new one
                    opened = await self._line(f"open {quote(NEW_DOCUMENT)}", self.browser)
                    document = await self._loaded(lambda d, before=before: d != before, opened, stopping)
                await asyncio.sleep(SETTLE_S)
                if self._touched_since(opened):
                    raise _No(BUSY)
                await self._paste(page, document, stopping)
                return
            except _No as no:
                why = str(no)
                if why not in (BUSY, CHANGED) or stopping():
                    raise
        raise _No(why)

    async def _pause(self, until: float, stopping) -> None:
        """Until the user has neither typed nor clicked for a moment."""
        waited = False
        while self._at_it(PAUSE_S):
            if stopping() or fronting.touched_s() is None:
                raise _No(FAILED)
            if time.monotonic() >= until:
                raise _No(BUSY)
            if not waited:
                waited = True
                await self.brain._does("Waiting until you pause, for Google Docs")
            await asyncio.sleep(0.2)
        if stopping():
            raise _No(FAILED)
        if waited:
            await self.brain._does("Putting it into Google Docs")

    async def _to_front(self, stopping) -> None:
        if self.brain.frontmost_app() == self.browser:
            return
        await self._line(f"open {quote(self.browser)}")
        until = time.monotonic() + FRONT_S
        while self.brain.frontmost_app() != self.browser:
            if stopping() or time.monotonic() >= until:
                raise _No(FAILED)
            await asyncio.sleep(0.2)

    async def _loaded(self, wanted, opened: float, stopping) -> str:
        """The id of the document that has opened. After a key or a click the page in front may be another one, a document of the
        user's own too: then it is not believed."""
        until, out = time.monotonic() + LOAD_S, None
        while time.monotonic() < until:
            if stopping():
                raise _No(FAILED)
            address = await self._address()
            if self.brain.frontmost_app() != self.browser:
                raise _No(CHANGED)
            if self._touched_since(opened):
                raise _No(BUSY)
            if (document := _document(address)) and wanted(document):
                self.url = address
                return document
            out = (out or time.monotonic()) if _signed_out(address) else None
            if out is not None and time.monotonic() - out >= SIGNED_OUT_S:
                raise _No(f"You are not signed in to Google in {self.browser}, so it is not in Google Docs.")
            await asyncio.sleep(0.3)
        raise _No(FAILED)

    async def _paste(self, page: str, document: str, stopping) -> None:
        async def still_there() -> str:
            """Looked at after the gate, right before the keys go. A click by then may be the user's yes to them."""
            for _ in range(10):
                if not self._at_it(0.5):
                    break
                await asyncio.sleep(0.2)
            else:
                return BUSY
            there = _document(await self._address()) == document and self.brain.frontmost_app() == self.browser
            return "" if there and not stopping() else CHANGED

        saved = self.clipboard.save()
        mine = self.clipboard.put(page)
        try:
            await self._line("press cmd+v", check=still_there)
            await asyncio.sleep(PASTE_S)
        finally:
            self.clipboard.restore(saved, mine)

    async def _line(self, line: str, browser: str = "", check=None) -> float:
        """One line through the gate and the client, like a model's; when it went. `check` says at that moment why it must not."""
        from .loop import STOPPED_BEFORE_SEND  # noqa: PLC0415 (it imports the steps, which import this)

        sink, refused, went = self.brain.executor, [], [time.monotonic()]
        send, done = sink.execute, len(self.brain.timings)

        async def look_first(cmd, frame):
            if check is not None and (why := await check()):
                refused.append(why)
                return ExecResult(cmd, error=STOPPED_BEFORE_SEND)
            went.append(time.monotonic())
            return await send(cmd, frame)

        sink.execute = look_first
        try:
            await self.brain.raw([line], browser)
        finally:
            sink.execute = send
        ran = self.brain.timings[done:]
        if refused:
            raise _No(refused[0])
        if not ran or any(t.extra.get("error") or t.extra.get("skipped") or t.extra.get("verdict") == "deny" for t in ran):
            raise _No(FAILED)
        return went[-1]

    async def _address(self) -> str | None:
        return await self.brain.page_address()

    def _touched_since(self, then: float) -> bool:
        return self._at_it(time.monotonic() - then)

    def _at_it(self, within: float) -> bool:
        """The user has typed or clicked in the last `within` seconds. Also when macOS does not say. Keys that Tantis pressed
        itself are not the user's."""
        ago = fronting.touched_s()
        if ago is None:
            return True
        s = self.brain.executor.s
        ours = next((s.clock.now() - t for t, verb, _ in reversed(s.acted) if verb != "open"), float("inf"))
        return ago < min(within, ours - 0.5)
