"""The "Work History" of an application on a site where nobody else fills it in: a list of jobs with "Add", and a form for
one job that opens there. 25 December: a site had made four entries out of the resume, one of them named "Company Name -
Job Title"; the owner: "list all 11 separately, delete any automatically made ones". So the list is made the same as the
user's own file (jobs.py): what the site made goes, and then the jobs of the file are added one by one.

"Cancel" is never pressed here: the button of the whole application has the same name.
"""

from __future__ import annotations

import re

from .. import jobs
from ..commands import quote
from .aim import _usable
from .cards import name_of
from .forms import Field, _text
from .sheet import is_on

_ADDS = re.compile(r"\W*add\b(?: (?:a|an|new|another|more|your|work|employment|job|professional|previous))* (?:history|experience|employment|job|position|employer)\W*", re.I)
_ENTRY = re.compile(r"\W*(edit|delete|remove)\b\W*\((.+)\)\W*", re.I | re.S)
_KEEPS = re.compile(r"\W*(?:done|save|add|ok|save (?:and|&) close|(?:save|add) (?:work history|experience|job|position|entry))\W*", re.I)
_SURE = re.compile(r"\W*(?:yes|ok|confirm|delete|remove|yes,? (?:delete|remove)(?: it)?|(?:delete|remove) (?:it|entry|work history|job))\W*", re.I)
_NOT_SURE = re.compile(r"\W*(?:no|cancel|keep(?: it)?|no,? (?:keep it|cancel|go back))\W*", re.I)
_ASKS = re.compile(r"\b(?:sure|want|really|like)\b.{0,30}\b(?:delete|remove)\b|\b(?:delete|remove) (?:this|the) (?:item|entry|job|position|experience|work history)\b.{0,20}\?", re.I)
MOST = 40  # more entries than anybody has: something else is wrong


def says(job: jobs.Job, entry: str) -> bool:
    """Whether "Acme - Intern , 2024-06 - Current" is this job."""
    said, (company, title, start, end) = jobs.plain(entry), job.key
    if company not in said or title not in said or start and start not in entry:
        return False
    return re.search(r"\b(?:current|present|now)\b", entry, re.I) is not None if end == "now" else end in entry


class WorkHistory:
    """Part of Application (apply.py)."""

    jobs: list[jobs.Job] = []

    def _buttons(self) -> list[tuple[str, dict]]:
        return [(name_of({**el, "value": ""}), el) for el in self.page_now if el.get("role") in ("AXButton", "AXLink") and isinstance(el.get("y"), int)]

    def adds_job(self) -> dict | None:
        return next((el for name, el in self._buttons() if _ADDS.fullmatch(name) and not el.get("grey")), None)

    def entries(self) -> list[tuple[str, dict]]:
        """The jobs that the page lists, each with its button to delete it."""
        return [(" ".join(m[2].split()), el) for name, el in self._buttons() if (m := _ENTRY.fullmatch(name)) and m[1].lower() != "edit"]

    @staticmethod
    def job_boxes(fields: list[Field]) -> dict[str, Field]:
        """The boxes of the form for one job, by what they want: "company", "start year"."""
        out: dict[str, Field] = {}
        for f in fields:
            what = jobs.asked(f.name)
            if (what == "current") != (f.kind == "check"):
                continue
            part = f.asks.rsplit("|", 1)[-1].strip() if what in ("start", "end") and "|" in f.asks else ""
            if what:
                out.setdefault(f"{what} {part}".strip(), f)
        return out

    def lists_jobs(self, fields: list[Field]) -> bool:
        """A step of the application with a list of jobs, or the open form for one, and the user's own jobs are not in it."""
        if not self.jobs or self.left.jobs_done:
            return False
        if "no" in self.asks_delete():
            return True  # left open by an earlier run
        if not (self.over or self.step_of()):
            return False
        return self.adds_job() is not None or {"company", "title"} <= set(self.job_boxes(fields)) and any(_KEEPS.fullmatch(n) for n, _ in self._buttons())

    in_job = False  # the form for one job is being filled in

    def same_names(self, fields: list[Field]) -> None:
        """ "Work History: City" is "City" once the heading has gone off the top. In the form for one job all boxes are about
        that job, so they keep the short name, and are found again wherever the page stands."""
        for f in fields if self.in_job else ():
            if f.others:
                f.label, f.asks, f.whole = (s.split(": ", 1)[-1] for s in (f.label, f.asks, f.whole))

    async def work_history(self) -> None:
        await self.tells("Filling in the work history")
        self.in_job = True
        try:
            await self._work_history()
        finally:
            self.in_job = False

    async def _work_history(self) -> None:
        if bad := next((j for j in self.jobs if jobs.lacks(j)), None):
            self.end(f"In your file {jobs.FILE}, {quote(bad.name)} has no line with {jobs.lacks(bad)}. Add it in Settings, under Apply with Simplify, then say: go on.", "A job lacks its dates")
        if (no := self.asks_delete().get("no")) is not None:  # about which entry is not known any more
            await self.click(no, name_of({**no, "value": ""}))
            await self.until(lambda _: not self.asks_delete() and self.adds_job() is not None, 6, 0.3)
        seen = await self._whole_form()
        if {"company", "title"} <= set(seen) and self.adds_job() is None and any(f.value.strip() for k, f in seen.items() if k != "current"):
            self.end("The form for one job is open and has something in it. Press Done or Cancel in it, then say: go on.", "A job is open")
        if not self.left.cleared:
            there = [said for said, _ in self.entries()]
            if len(there) != len(self.jobs) or not all(any(says(j, e) for e in there) for j in self.jobs):
                await self._clear()
            self.left.cleared = True
        for job in self.jobs:
            if any(says(job, said) for said, _ in self.entries()):
                continue
            await self._add(job)
        self.left.jobs_done = True
        self.left.changed.append(f"Work history ({len(self.jobs)} jobs)")

    async def _whole_form(self) -> dict[str, Field]:
        seen = await self.survey()
        self._lower = seen[1] if seen else 0
        return self.job_boxes(seen[0].fields if seen else (await self.read()).fields)

    _lower = 0

    async def _press(self, find) -> bool:
        """Presses what `find` finds in the whole page, once it stands in the window."""
        if (el := find()) is None or await self.bring(el, 0) is None or (el := find()) is None:
            return False
        await self.click(el, name_of({**el, "value": ""}))
        return True

    # -------------------------------------------------------------- what the site made
    def asks_delete(self) -> dict[str, dict]:
        """The buttons of "Are you sure you want to delete this item?", by what they say: "yes", "no". While it is open,
        accessibility may tell of nothing else. 25 December, 10:43: all four entries passed for deleted, and none was."""
        if not any(_ASKS.search(_text(el)) for el in self.page_now if el.get("role") == "AXStaticText"):
            return {}
        found = [(n, el) for n, el in self._buttons() if _usable(el) and not _ENTRY.fullmatch(n)]
        return {k: el for k, rx in (("no", _NOT_SURE), ("yes", _SURE)) if (el := next((el for n, el in found if rx.fullmatch(n)), None)) is not None}

    async def _clear(self) -> None:
        listed = lambda _=None: self.adds_job() is not None and not self.asks_delete()  # noqa: E731
        for _ in range(MOST):
            await self.until(listed, 5, 0.3)
            there = self.entries()
            if not there and listed():
                return
            said, many = there[0][0] if there else "a job", len(there)
            gone = lambda _=None, n=many: listed() and len(self.entries()) < n  # noqa: E731
            if await self._press(lambda s=said: next((el for e, el in self.entries() if e == s), None)):
                await self.until(lambda _, gone=gone: gone() or "yes" in self.asks_delete(), 6, 0.3)
                if (el := self.asks_delete().get("yes")) is not None:
                    await self.click(el, name_of({**el, "value": ""}))
                    await self.until(gone, 10, 0.3)
            if not gone():
                self.end(f"I could not delete {quote(said[:90])}, which the site made from your resume. Delete it, then say: go on.", "A job is yours to delete")
            self.b._log("apply_job_deleted")
            await self.rest(0.4)

    # -------------------------------------------------------------- the user's own
    async def _add(self, job: jobs.Job) -> None:
        boxes = await self._whole_form()
        if not {"company", "title"} <= set(boxes):
            if not await self._press(self.adds_job):
                self.end(f"I see no button to add {quote(job.name)}. Have a look, then say: go on.", "The page needs you")
            ok, _ = await self.until(lambda p: {"company", "title"} & set(self.job_boxes(p.fields)), 12, 0.3)
            if not ok:
                self.end(f"I pressed the button to add {quote(job.name)}, and no form came. Have a look, then say: go on.", "The page needs you")
        open_ = await self._fill(job)
        if open_:
            self.end(f"The form for {quote(job.name)} is open, and I could not fill in: {', '.join(open_)}. Do that and press Done, then say: go on.", "A job needs you")
        ok = False
        for _ in range(2):  # the description grows while it is typed, and "Done" moves away from under the pointer
            await self._press(lambda: next((el for n, el in self._buttons() if _KEEPS.fullmatch(n)), None))
            ok, _ = await self.until(lambda _: any(says(job, said) for said, _ in self.entries()), 10, 0.3)
            if ok or not {"company", "title"} <= set(await self._whole_form()):
                break
        self.b._log("apply_job", ok=ok)
        if not ok:
            left = [f.name for f in (await self._whole_form()).values() if f.required and not f.value.strip() or f.el.get("invalid")]
            self.end(f"I filled in {quote(job.name)}, but it is not in the list" + (f". Still open: {', '.join(left)}" if left else "") + ". Have a look and press Done, then say: go on.", "A job needs you")

    @staticmethod
    def _ways(job: jobs.Job, k: str, f: Field) -> list[str]:
        ways = jobs.ways(job, *k.split())
        # In a box of one line a line break is the Return key.
        return ways if f.el.get("role") == "AXTextArea" else [" ".join(w.split()) for w in ways]

    async def _fill(self, job: jobs.Job) -> list[str]:
        """Every box of the form for one job. Read anew after each: the months come with the year, the states with the
        country. What could not be filled in and must be."""
        order = ("company", "title", "start year", "start month", "start", "current", "end year", "end month", "end", "city", "country", "state", "description")
        tries: dict[str, int] = {}
        open_: dict[str, str] = {}
        boxes: dict[str, Field] = {}
        for _ in range(60):
            boxes = await self._whole_form()
            todo = None
            for k in order:
                f = boxes.get(k)
                if f is None or tries.get(k, 0) > 2 or job.current and k.startswith("end"):
                    continue
                if k == "current":
                    if (is_on(f.el) or bool(f.value)) == job.current:
                        continue
                elif not (ways := self._ways(job, k, f)):
                    if f.required and not f.value.strip():
                        open_[k] = f.name
                    continue
                elif self.is_right(f, ways):
                    open_.pop(k, None)
                    continue
                todo = k, f
                break
            if todo is None:
                break
            k, f = todo
            tries[k] = tries.get(k, 0) + 1
            open_[k] = f.name
            if f.el.get("grey"):  # it wakes up a moment after the one before it
                await self.rest(0.5)
                continue
            here = await self.bring(f.el, self._lower, f)
            if not isinstance(here, Field):
                continue
            if k == "current":
                await self.click(here.el, here.name)
                await self.rest(0.5)
                now = (await self._whole_form()).get(k)
                right = now is not None and (is_on(now.el) or bool(now.value)) == job.current
            else:
                page = await self.read()
                right = await {"popup": self.choose, "radio": self.pick_radio}.get(here.kind, self.write)(here, ways, page)
            if right:
                open_.pop(k, None)
            self.b._log("apply_job_box", box=k, ok=bool(right))
        if not job.current and any(k.startswith("start") for k in boxes) and not any(k.startswith("end") for k in boxes):
            open_["end"] = "End Date"  # not found is not filled in: it was passed over without a word
        return list(open_.values())
