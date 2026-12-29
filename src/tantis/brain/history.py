"""The "Work History" of an application on a site where nobody else fills it in: a list of jobs with "Add", and a form for
one job that opens there. 25 December: a site had made four entries out of the resume, one of them named "Company Name -
Job Title"; the owner: "list all 11 separately, delete any automatically made ones". So the list is made the same as the
user's own file (jobs.py): what the site made goes, and then the jobs of the file are added one by one.

"Cancel" is never pressed here: the button of the whole application has the same name.
"""

from __future__ import annotations

import re

from .. import details, jobs
from ..commands import quote
from .aim import _usable
from .cards import name_of
from . import forms
from .forms import _HEADINGS, Field, _text
from .sheet import is_on

_ADDS = re.compile(r"\W*add\b(?: (?:a|an|new|another|more|your|work|employment|job|professional|previous))* (?:history|experience|employment|job|position|employer)\W*", re.I)
_ENTRY = re.compile(r"\W*(edit|delete|remove)\b\W*\((.+)\)\W*", re.I | re.S)
_KEEPS = re.compile(r"\W*(?:done|save|add|ok|save (?:and|&) close|(?:save|add) (?:work history|experience|job|position|entry))\W*", re.I)
_SURE = re.compile(r"\W*(?:yes|ok|confirm|delete|remove|yes,? (?:delete|remove)(?: it)?|(?:delete|remove) (?:it|entry|work history|job))\W*", re.I)
_NOT_SURE = re.compile(r"\W*(?:no|cancel|keep(?: it)?|no,? (?:keep it|cancel|go back))\W*", re.I)
_ASKS = re.compile(r"\b(?:sure|want|really|like)\b.{0,30}\b(?:delete|remove)\b|\b(?:delete|remove) (?:this|the) (?:item|entry|job|position|experience|work history)\b.{0,20}\?", re.I)
MOST = 40  # more entries than anybody has: something else is wrong
# 28 December, other systems: the button is only "Add" or "Add Another", under the heading of the section, and each job's
# boxes stay in the page, one block under the other, with no "Done".
_ADD = re.compile(r"\W*(?:\+ ?)?add(?: another| more| new| entry)?\W*", re.I)
_ADDS_SCHOOL = re.compile(r"\W*(?:\+ ?)?add (?:(?:a|an|another|more|your|new) )*(?:education|school|degree|college|university)(?: (?:history|entry|experience))?\W*", re.I)
_DIGITS_FIRST = re.compile(r"\bmm\b|\bm\b", re.I)
_PART = re.compile(r"(?:job )?(?:start|end|from|to)(?: date)? (month|year)\b\W*(?:\(.*)?", re.I)  # "Start Year", with no "Start Date" over it


def says(job: jobs.Job, entry: str) -> bool:
    """Whether "Acme - Intern , 2024-06 - Current" is this job."""
    said, (company, title, start, end) = jobs.plain(entry), job.key
    if company not in said or title not in said or start and start not in entry:
        return False
    return re.search(r"\b(?:current|present|now)\b", entry, re.I) is not None if end == "now" else end in entry


class WorkHistory:
    """Part of Application (apply.py)."""

    jobs: list[jobs.Job] = []

    def _buttons(self, page: list[dict] | None = None) -> list[tuple[str, dict]]:
        return [(name_of({**el, "value": ""}), el) for el in (self.page_now if page is None else page) if el.get("role") in ("AXButton", "AXLink") and isinstance(el.get("y"), int)]

    def adds_job(self, page: list[dict] | None = None) -> dict | None:
        return next((el for name, el in self._buttons(page) if _ADDS.fullmatch(name) and not el.get("grey")), None) or self.adds_under("jobs", page)

    def adds_under(self, section: str, page: list[dict] | None = None) -> dict | None:
        """A button that says no more than "Add", under a heading of this kind, the nearest above it."""
        heads = [(el["y"], k) for el in (self.page_now if page is None else page) if el.get("role") == "AXStaticText" and isinstance(el.get("y"), int)
                 for k, rx in _HEADINGS.items() if 3 < len(said := details.clean_label(_text(el))) <= 60 and rx.fullmatch(said)]  # fmt: skip
        return next((el for name, el in self._buttons(page) if _ADD.fullmatch(name) and not el.get("grey") and max(((y, k) for y, k in heads if y < el["y"]), default=(0, ""))[1] == section), None)

    def adds_school(self) -> dict | None:
        return next((el for name, el in self._buttons() if _ADDS_SCHOOL.fullmatch(name) and not el.get("grey")), None) or self.adds_under("schools")

    def entries(self) -> list[tuple[str, dict]]:
        """The jobs that the page lists, each with its button to delete it."""
        return [(" ".join(m[2].split()), el) for name, el in self._buttons() if (m := _ENTRY.fullmatch(name)) and m[1].lower() != "edit"]

    block = 0  # which block of boxes is meant, where each job has its own in the page
    inline = False
    _controls: list[dict] = []  # the whole page that `fields` were read from

    def job_boxes(self, fields: list[Field], block: int | None = None) -> dict[str, Field]:
        """The boxes of the form for one job, by what they want: "company", "start year"."""
        found = []
        for f in fields:
            what = jobs.asked(f.name)
            if (what == "current") != (f.kind == "check") or not what:
                continue
            part = f.asks.rsplit("|", 1)[-1].strip() if what in ("start", "end") and "|" in f.asks else ""
            if not part and (m := _PART.fullmatch(details.clean_label(f.name).rsplit(": ", 1)[-1])):
                part = m[1].lower()
            found.append((f"{what} {part}".strip(), f))
        if self.inline:
            found = self._one_block(found, self.block if block is None else block, fields)
        out: dict[str, Field] = {}
        for k, f in found:
            out.setdefault(k, f)
        return out

    def _one_block(self, found: list[tuple[str, Field]], at: int, fields: list[Field]) -> list[tuple[str, Field]]:
        """28 December: "To (Actual or Expected)" of a school was taken for the end of a job. A block is what stands from
        one company or title to the next, under no heading but the jobs' own, and above the button that adds one."""
        texts = [el for el in self._controls if el.get("role") == "AXStaticText" and _text(el) and isinstance(el.get("y"), int)]
        heads = forms._headings(texts, fields)
        found = sorted((x for x in found if next((kind for y, _, kind in reversed(heads) if y < x[1].el["y"]), "jobs") in ("jobs", "them")), key=lambda x: x[1].el["y"])
        starts: list[int] = []
        have: set[str] = set()
        for k, f in found:
            if k in ("company", "title") and (not starts or k in have):
                starts.append(f.el["y"])
                have = set()
            have.add(k)
        if at >= len(starts):
            return []
        add = self.adds_job(self._controls)
        below = add["y"] if add is not None and add["y"] > starts[-1] else 10**9
        lo, hi = starts[at] - 4, starts[at + 1] - 4 if at + 1 < len(starts) else below
        return [x for x in found if lo <= x[1].el["y"] < hi]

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
        self.in_job, self.last_read = True, None  # the boxes are named differently from here on
        try:
            await self._work_history()
        finally:
            self.in_job, self.last_read = False, None

    async def _work_history(self) -> None:
        if bad := next((j for j in self.jobs if jobs.lacks(j)), None):
            self.end(f"In your file {jobs.FILE}, {quote(bad.name)} has no line with {jobs.lacks(bad)}. Add it in Settings, under Apply with Simplify, then say: go on.", "A job lacks its dates")
        if (no := self.asks_delete().get("no")) is not None:  # about which entry is not known any more
            await self.click(no, name_of({**no, "value": ""}))
            await self.until(lambda _: not self.asks_delete() and self.adds_job() is not None, 6, 0.3)
        self.block, self.inline = 0, False
        seen = await self._whole_form()
        if {"company", "title"} <= set(seen) and self.adds_job() is not None and not self.entries():
            return await self._blocks()  # the boxes of each job stay in the page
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
            if await self._add(job) == "block":
                return await self._blocks()
        self.left.jobs_done = True
        self.left.changed.append(f"Work history ({len(self.jobs)} jobs)")

    async def _whole_form(self) -> dict[str, Field]:
        return self.job_boxes(await self._all_fields())

    async def _all_fields(self) -> list[Field]:
        seen = await self.survey()
        self._lower = seen[1] if seen else 0
        page = seen[0] if seen else await self.look()
        self._controls = page.controls
        return page.fields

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

    # -------------------------------------------------------------- one block of boxes for each job
    async def _blocks(self) -> None:
        """Nothing is deleted here. A job whose company and title stand in a block already gets what that block lacks; each
        other one gets an empty block, a new one where there is none."""
        self.inline = True
        for job in self.jobs:
            at = await self._block_of(job)
            if at is None:
                if not await self._press(self.adds_job):
                    self.end(f"I see no button to add {quote(job.name)}. Have a look, then say: go on.", "The page needs you")
                ok, _ = await self.until(lambda _, n=self.blocks_seen: self._count(self.page_now) > n, 8, 0.3)
                if not ok or (at := await self._block_of(job)) is None:
                    self.end(f"I pressed the button to add {quote(job.name)}, and no boxes came. Have a look, then say: go on.", "The page needs you")
            self.block = at
            if open_ := await self._fill(job):
                self.end(f"For {quote(job.name)} I could not fill in: {', '.join(open_)}. Do that, then say: go on.", "A job needs you")
            self.b._log("apply_job", ok=True)
        self.block = 0
        self.left.jobs_done = True
        self.left.changed.append(f"Work history ({len(self.jobs)} jobs)")

    blocks_seen = 0

    def _count(self, page: list[dict]) -> int:
        return sum(1 for el in page if el.get("role") in ("AXTextField", "AXComboBox") and jobs.asked(str(el.get("title") or el.get("label") or "")) == "company")

    async def _block_of(self, job: jobs.Job) -> int | None:
        """The block that is this job's, or else the first empty one."""
        fields = await self._all_fields()
        self.blocks_seen = self._count(self.page_now)
        empty, i = None, 0
        while {"company", "title"} & set(boxes := self.job_boxes(fields, i)):
            have = [jobs.plain(boxes[k].value) if k in boxes else "" for k in ("company", "title")]
            if have == [jobs.plain(job.company), jobs.plain(job.title)]:
                return i
            if empty is None and not any(have):
                empty = i
            i += 1
        return empty

    # -------------------------------------------------------------- the user's own
    async def _add(self, job: jobs.Job) -> str | None:
        boxes = await self._whole_form()
        if not {"company", "title"} <= set(boxes):
            if not await self._press(self.adds_job):
                self.end(f"I see no button to add {quote(job.name)}. Have a look, then say: go on.", "The page needs you")
            ok, _ = await self.until(lambda p: {"company", "title"} & set(self.job_boxes(p.fields)), 12, 0.3)
            if not ok:
                self.end(f"I pressed the button to add {quote(job.name)}, and no form came. Have a look, then say: go on.", "The page needs you")
        inline = not self.entries() and self.adds_job() is not None  # a list that opens a form takes its "Add" away
        if inline:
            return "block"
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
        if k.endswith(" month") and (_DIGITS_FIRST.search(f.hint) or f.el.get("role") == forms.NUMBER):
            ways = sorted(ways, key=lambda w: not w.isdigit())  # a box of two digits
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
                page = await self.look()
                right = await {"popup": self.choose, "radio": self.pick_radio}.get(here.kind, self.write)(here, ways, page)
            if right:
                open_.pop(k, None)
            self.b._log("apply_job_box", box=k, ok=bool(right))
        if not job.current and any(k.startswith("start") for k in boxes) and not any(k.startswith("end") for k in boxes):
            open_["end"] = "End Date"  # not found is not filled in: it was passed over without a word
        return list(open_.values())
