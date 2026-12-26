"""25 December: an application without Simplify has a page "Work History". The site had made four jobs of the resume, one of
them named "Company Name - Job Title". The owner: "list all 11 separately, delete any automatically made ones". Made up."""

import asyncio

import pytest

from test_apply_dec24 import no_waiting  # noqa: F401
from test_apply_over_the_job_dec25 import LISTS, Over, resume  # noqa: F401
from test_sheet_dec22 import control, text

from qwenfall import details, jobs
from qwenfall.brain import history

FILE = """# made up
Job title: Baker
Company: Rye House
Start: Jun 2024
End: Present
City: Lakewood
State: New Jersey
Country: United States
Description:
- Baked 40 loaves a day
- To: be told apart from an end

Job title: Usher
Company: The Lyric
Start: Jan 2023
End: May 2024
City:
State:
Country: United States
Description:
- Showed people to their seats

Job title: Night Usher
Company: The Lyric
Start: Mar 2023
End: May 2024
City: Trenton
State: NJ
Country: USA
Description:
"""
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
CHOICES = {"Year": [str(y) for y in range(2026, 2014, -1)], "Month": MONTHS, "Country": ["Canada", "Mexico", "United States"], "State/Region": ["Indiana", "New Jersey", "New York"]}


class Site(Over):
    """The page as the browser told it: entries with "Edit (...)" and "Delete (...)", and a form for one job in its place."""

    def __init__(self, resume, made=("Rye House - Baker , 2024-06 - Current", "Company Name - Job Title , 2022-06 - 2023-09"), asks_first="", needs=(), named=True, one_line=False, **known):  # noqa: F811
        self.made, self.asks_first, self.needs, self.named, self.one_line = list(made), asks_first, set(needs), named, one_line
        self.job, self.asking, self.saved, self.deleted = None, "", [], []
        super().__init__(resume, stage=3, **known)
        self.form_jobs = jobs.read(FILE)

    def step(self):
        if self.stage != 3:
            return super().step()
        head = [text("SUMMER INTERN, DATA ENGINEERING", 576, 158, 415, 14), text("STEP 3 OF 5", 541, 192, 85, 14)]
        ends = lambda y: [control("AXButton", n, 540, y + 46 * i, 487, 32) for i, n in enumerate(("CONTINUE", "BACK", "CONTINUE LATER", "CANCEL"))]  # noqa: E731
        if self.job is None:
            out = [*head, text("Work History", 544, 307, 91, 16), control("AXButton", "ADD NEW WORK HISTORY", 560, 392, 447, 42)]
            for i, said in enumerate(self.made):
                y = 460 + 90 * i
                out += [text(said, 613, y, 300, 15), control("AXButton", "", 853, y + 37, 62, 32, label=f"Edit ({said})"), control("AXButton", "", 915, y + 37, 83, 32, label=f"Delete ({said})")]
            if self.asking:  # it stands still in the middle of the window, whatever is behind it
                layer = {"layer": "dialog"} if self.asks_first == "dialog" else {}
                asks = [{**el, "y": el["y"] + self.at, **layer} for el in (text("Are you sure you want to delete this item?", 600, 400, 304, 16), control("AXButton", "YES", 790, 440, 60, 36), control("AXButton", "NO", 866, 440, 50, 36))]
                if self.asks_first != "beside":
                    return asks  # accessibility is told of nothing else while the question is open
                out += asks
            return [*out, *ends(480 + 90 * len(self.made))]
        out, now = list(head), self.job.get("Current")
        for d, over, y in (("Start Date", 274, 303), ("End Date", 369, 436)):
            out.append(text(d, 573, over, 72, 14))
            if d == "End Date":  # the switch stands between the name of the date and its lists
                # What takes the click is three times as wide as its knob, and reaches over the first letters of its name.
                out += [control("AXCheckBox", "Current" if self.named else "", 521, 389, 114, 38, value="1" if now else "0"), text("Current", 611, 400, 54, 14)]
            for part, x, w in (("Year", 573, 219), ("Month", 800, 265)):
                out += self.box(f"{d} {part}", part, x, y, w, list_=True, enabled=not (part == "Month" and not self.job.get(f"{d} Year") or d == "End Date" and now))
        for q, y in (("Company Name", 523), ("Job Title", 580), ("City", 653), ("Country", 710), ("State/Region", 767)):
            out += self.box(q, q, 571, y, 496, list_=q in CHOICES)
        out += self.box("Description", "Description", 571, 840, 496, role="AXTextField" if self.one_line else "AXTextArea")
        return [*out, control("AXButton", "DONE", 563, 902, 512, 36), control("AXButton", "CANCEL", 563, 949, 512, 36)]

    def box(self, key, name, x, y, w, h=40, list_=False, enabled=True, role="AXTextField"):
        has = self.job.get(key, "")
        el = control("AXPopUpButton" if list_ else role, "" if list_ else name, x, y, w, h, required=key in self.needs)
        return [text(name, x + 12, y - 6 if has else y + 12, 60, 11 if has else 14), {**el, "id": key, **({"value": has} if has else {}), **({} if enabled else {"enabled": False})}]

    def pressed(self, hit):
        name = hit.get("title") or hit.get("label") or ""
        if self.stage != 3:
            return super().pressed(hit)
        if hit["role"] == "AXMenuItem":
            self.job[self.open_list], self.open_list = name, ""
        elif name == "ADD NEW WORK HISTORY":
            self.job = {}
        elif name.startswith("Delete ("):
            if self.asks_first:
                self.asking = name[8:-1]
            else:
                self.gone(name[8:-1])
        elif name == "YES":
            self.gone(self.asking)
        elif name == "NO":
            self.asking = ""
        elif name == "Current" or hit["role"] == "AXCheckBox":
            self.job["Current"] = not self.job.get("Current")
        elif name == "DONE":
            if not any(not self.job.get(k) for k in self.needs):
                g = self.job.get
                month = lambda d: f"{g(d + ' Year')}-{MONTHS.index(g(d + ' Month')) + 1:02}"  # noqa: E731
                self.saved.append(self.job)
                self.made.append(f"{g('Company Name')} - {g('Job Title')} , {month('Start Date')} - {'Current' if g('Current') else month('End Date')}")
                self.job = None
        elif hit["role"] == "AXPopUpButton":
            if hit.get("enabled") is not False:
                self.open_list = hit["id"]
        elif name == "CONTINUE":
            self.names.append(name)
            self.go_to(4)
        else:
            self.names.append(name)
            self.focus = hit.get("id") or name

    def gone(self, said):
        self.made.remove(said)
        self.deleted.append(said)
        self.asking = ""

    def all(self):
        shown = super().all()
        if self.stage == 3 and self.open_list and self.open_list not in LISTS:
            lines = CHOICES[self.open_list.split(" ")[-1]]
            shown = [control("AXMenuItem", n, 560, 300 + 24 * i, 300, 24, layer="menu") for i, n in enumerate(lines)] + shown
        return shown

    def do(self, line):
        verb, _, rest = line.partition(" ")
        if self.stage == 3 and self.job is not None and verb == "type" and self.focus:
            self.did.append(line)
            self.job[self.focus] = rest.strip('"').replace("\\n", "\n")
            self.refresh()
            return None
        return super().do(line)


@pytest.mark.parametrize(("asks_first", "named"), [("", True), ("beside", True), ("hides", True), ("dialog", True), ("hides", False)])
def test_what_the_site_made_goes_and_every_job_of_the_file_comes(resume, asks_first, named):  # noqa: F811
    page = Site(resume, asks_first=asks_first, named=named)
    said = asyncio.run(page.go())
    assert "is sent" in said, (said, page.did[-6:])
    assert page.deleted == ["Rye House - Baker , 2024-06 - Current", "Company Name - Job Title , 2022-06 - 2023-09"]
    assert page.made == ["Rye House - Baker , 2024-06 - Current", "The Lyric - Usher , 2023-01 - 2024-05", "The Lyric - Night Usher , 2023-03 - 2024-05"]
    first, second, third = page.saved
    assert first["Current"] and "End Date Year" not in first and first["City"] == "Lakewood" and first["State/Region"] == "New Jersey" and first["Country"] == "United States"
    assert first["Description"] == "- Baked 40 loaves a day\n- To: be told apart from an end"
    assert not second.get("Current") and "City" not in second and "State/Region" not in second and "Description" not in third and third["State/Region"] == "New Jersey"
    assert not {"CANCEL", "CONTINUE LATER", "BACK", "NO"} & set(page.names)


def test_an_open_question_of_an_earlier_run_is_answered_with_no_and_asked_again(resume):  # noqa: F811
    """25 December, 10:43: the question had hidden the list, so all four entries passed for deleted."""
    page = Site(resume, asks_first="hides")
    page.asking = page.made[0]
    page.refresh()
    assert "is sent" in asyncio.run(page.go()) and len(page.deleted) == 2 and len(page.saved) == 3 and "Apply Now" not in page.names


def test_an_entry_that_does_not_go_is_told_and_nothing_is_added(resume):  # noqa: F811
    page = Site(resume, asks_first="hides")
    page.gone = lambda said: setattr(page, "asking", "")
    said = asyncio.run(page.go())
    assert "could not delete" in said and "Rye House" in said and not page.saved and not page._script.left.cleared


def test_a_description_of_one_line_gets_no_line_breaks(resume):  # noqa: F811
    page = Site(resume, one_line=True)
    assert "is sent" in asyncio.run(page.go()) and page.saved[0]["Description"] == "- Baked 40 loaves a day - To: be told apart from an end"


def test_a_page_that_is_still_loading_is_waited_for(resume):  # noqa: F811
    """25 December, 10:42: "Apply to this application" while the page came up went to the model, which looked at a blank page."""
    page, reads = Site(resume), []
    whole = page.all_of_it

    async def later(frame):
        reads.append(1)
        return await whole(frame) if len(reads) > 4 else []

    page.whole_page = later
    assert "is sent" in asyncio.run(page.go())


def test_a_list_that_is_right_already_stays(resume):  # noqa: F811
    made = ["The Lyric - Night Usher , 2023-03 - 2024-05", "Rye House - Baker , 2024-06 - Current", "The Lyric - Usher , 2023-01 - 2024-05"]
    page = Site(resume, made=made)
    assert "is sent" in asyncio.run(page.go()) and page.made == made and not page.deleted and not page.saved


def test_what_is_needed_and_not_in_the_file_is_theirs_and_it_goes_on_after_it(resume):  # noqa: F811
    page = Site(resume, needs=["City"])
    said = asyncio.run(page.go())
    assert "Usher at The Lyric" in said and "City" in said and len(page.saved) == 1 and page.job is not None
    page.job["City"] = "Trenton"  # by hand, and "Done"
    page.pressed({"role": "AXButton", "title": "DONE"})
    page.did, page._script, page._script_task, page._form = [], None, None, None
    said = asyncio.run(page.go())
    assert "is sent" in said and len(page.made) == 3 and len(page.saved) == 3 and len(page.deleted) == 2


def test_a_form_that_they_have_begun_is_not_touched(resume):  # noqa: F811
    page = Site(resume)
    page.job = {"Company Name": "Rye House"}
    page.refresh()
    assert "Press Done or Cancel" in asyncio.run(page.go()) and page.job == {"Company Name": "Rye House"} and not page.deleted


def test_without_the_file_the_list_stays_as_it_is(resume):  # noqa: F811
    page = Site(resume)
    page.form_jobs = []
    assert "is sent" in asyncio.run(page.go()) and not page.deleted and not page.saved


def test_a_job_without_its_dates_is_told_before_anything_is_deleted(resume):  # noqa: F811
    page = Site(resume)
    page.form_jobs = jobs.read("Job title: Baker\nCompany: Rye House\nStart: 2024\nEnd: Present")
    assert "start month and year" in asyncio.run(page.go()) and not page.deleted


def test_the_file(tmp_path):
    (tmp_path / jobs.FILE).write_text(FILE)
    got = jobs.load(str(tmp_path))
    assert [j.name for j in got] == ["Baker at Rye House", "Usher at The Lyric", "Night Usher at The Lyric"] and jobs.load(str(tmp_path / "none")) == [] and jobs.load("") == []
    assert [j.key[2:] for j in got] == [("2024-06", "now"), ("2023-01", "2024-05"), ("2023-03", "2024-05")]
    assert jobs.ways(got[2], "state") == ["NJ", "New Jersey"] and jobs.ways(got[0], "start", "month")[:3] == ["June", "Jun", "06"]


@pytest.mark.parametrize(
    ("label", "what"),
    [("Company Name", "company"), ("Job Title", "title"), ("State/Region", "state"), ("Work History: City", "city"), ("Start Date (year)", "start"), ("End Date", "end"), ("Description", "description"),
     ("Current", "current"), ("I currently work here", "current"), ("First Name", ""), ("Mobile Phone", ""), ("Are you currently employed by us?", ""), ("Reason for leaving", "")],
)  # fmt: skip
def test_what_a_box_wants(label, what):
    assert jobs.asked(label) == what


def test_the_buttons():
    assert all(history._ADDS.fullmatch(x) for x in ("ADD NEW WORK HISTORY", "Add another job", "Add Work Experience", "+ Add position"))
    assert not any(history._ADDS.fullmatch(x) for x in ("ADD NEW EDUCATION", "Add", "Add reference", "Add job alert", "Add to favorites"))
    baker, usher, night = jobs.read(FILE)
    assert history.says(usher, "The Lyric - Usher , 2023-01 - 2024-05") and not history.says(usher, "The Lyric - Night Usher , 2023-03 - 2024-05") and not history.says(baker, "Company Name - Job Title , 2024-06 - Current")
    assert details.STATES["nj"]
