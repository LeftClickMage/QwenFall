"""24 December, 17:19, on two made-up sites: the site took back what had been picked from a list, its letters stayed in the
box, and the page refused to go on. One was pressed four times and given up, the other every 16 seconds without end."""

import asyncio

import pytest

from test_apply_dec24 import no_waiting  # noqa: F401
from test_apply_whole_page_dec24 import LongForm
from test_sheet_dec22 import control, text

LINE = "Lakewood, NJ, USA"


class Forgetful(LongForm):
    """`forgets`: how often the site takes the pick back. `says`: how it complains, and where."""

    def __init__(self, says="under", forgets=1, **wrong):
        self.says, self.forgets, self.picked, self.refused, self.presses, self.listed = says, forgets, False, False, 0, False
        super().__init__(City="", **wrong)

    def all(self):
        out = super().all()
        if self.sent:
            return out
        for el in out:
            if el.get("title") == "City":
                el["role"], city = "AXComboBox", el
        if self.refused and self.says == "under":
            out.append(text("This field is required", 100, city["y"] + 34, 200, 14))
        if self.refused and self.says == "list":
            out += [text("Your form needs corrections", 100, 20 - self.at, 300, 20), text("Missing entry for required field: City", 100, 44 - self.at, 400, 16)]
        if self.listed:
            out.append(control("AXStaticText", "", 110, city["y"] + 36, 300, 22) | {"value": LINE, "role": "AXMenuItem", "title": LINE})
        return out

    def do(self, line):
        super().do(line)
        if line.startswith("type") and getattr(self, "focus", "") == "City":
            self.listed = True
        self.refresh()

    def pressed(self, hit):
        if hit.get("title") == LINE:
            self.listed, self.values["City"] = False, "Lakewood"
            self.picked, self.forgets = self.forgets <= 0, self.forgets - 1
        elif hit["title"] == "Submit application" and not self.picked:
            self.refused, self.presses = True, self.presses + 1
        else:
            super().pressed(hit)


@pytest.mark.parametrize("says", ["under", "list"])
@pytest.mark.parametrize("forgets", [0, 1])
def test_what_the_page_calls_missing_is_picked_again(says, forgets):
    page = Forgetful(says, forgets)
    asyncio.run(page.go())
    assert page.sent and page.picked and page.presses == forgets


@pytest.mark.parametrize("says", ["under", "list", "nothing"])
def test_the_last_button_is_not_pressed_for_ever(says):
    page = Forgetful(says, 99)
    asyncio.run(page.go())
    assert not page.sent and 1 <= page.presses <= 4, page.did
    assert any(line.startswith("answer") for line in page.did)  # and the user is told
