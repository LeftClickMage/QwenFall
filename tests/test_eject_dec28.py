""" "Eject my SD card" (28 December): no rule read it, and the small model clicked at an icon that was not there."""

import json
import subprocess
from pathlib import Path

import pytest
from test_chores_dec28 import go

from tantis import cards, chores
from tantis.brain import chore
from tantis.server.dispatch import DryRunOnly

DATA = Path(__file__).parent / "data"
CARD = cards.Disk(Path("/Volumes/Untitled"), True)
CARD_2 = cards.Disk(Path("/Volumes/EOS_DIGITAL"), True)
STICK = cards.Disk(Path("/Volumes/T7"), False)


class Disks:
    """diskutil: what was ejected, and what macOS answers for a disk in use."""

    def __init__(self, monkeypatch, *there, told=None, slow=()):
        self.there, self.told, self.slow, self.ran = list(there), told or {}, slow, []
        monkeypatch.setattr(cards, "disks", lambda: list(self.there))
        monkeypatch.setattr(cards, "made_by", lambda _: "")
        monkeypatch.setattr(chore.os.path, "ismount", lambda p: any(d.path == Path(p) for d in self.there))

    def __call__(self, command, timeout=0):
        self.ran.append(command)
        assert command[:2] == ["/usr/sbin/diskutil", "eject"] and "force" not in command
        path = Path(command[2])
        if path.name in self.slow:
            raise subprocess.TimeoutExpired(command, timeout)
        if path.name in self.told:
            return subprocess.CompletedProcess(command, 1, self.told[path.name], "")
        self.there = [d for d in self.there if d.path != path]
        return subprocess.CompletedProcess(command, 0, f"Disk {path} ejected\n", "")


IN_USE = "Unmount of disk5 failed: at least one volume could not be unmounted\nUnmount was dissented by PID 510 ({})\nDissenter parent PPID 1 (/sbin/launchd)\n"


def out(r):
    return [Path(c[2]).name for c in r.mac.ran]


@pytest.mark.parametrize("said", ["Eject my SD card.", "Checked my SD card.", "safely remove the memory card", "take my SD card out", "unmount the card", "eject it", "eject everything", "eject Untitled"])
def test_the_card_is_ejected_without_a_model(monkeypatch, tmp_path, said):
    r = go(monkeypatch, tmp_path, said, mac=Disks(monkeypatch, CARD))
    assert out(r) == ["Untitled"] and r.says == ["Ejected \u201cUntitled\u201d. You can take it out now."] and not r.errors


def test_the_kind_that_is_said_is_taken(monkeypatch, tmp_path):
    assert out(go(monkeypatch, tmp_path, "eject my external drive", mac=Disks(monkeypatch, CARD, STICK))) == ["T7"]
    assert out(go(monkeypatch, tmp_path, "eject the SD card", mac=Disks(monkeypatch, CARD, STICK))) == ["Untitled"]
    assert out(go(monkeypatch, tmp_path, "eject all drives and cards", mac=Disks(monkeypatch, CARD, STICK))) == ["Untitled", "T7"]


def test_never_another_disk_instead(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "eject my SD card", mac=Disks(monkeypatch, STICK))
    assert not r.mac.ran and "no SD card" in r.errors[0] and "T7" in r.errors[0]
    r = go(monkeypatch, tmp_path, "eject my SD card", mac=Disks(monkeypatch))
    assert r.errors == ["I see no SD card on this Mac, so there is nothing to eject."]


def test_of_two_it_asks_which(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "eject my SD card", "eject the EOS_DIGITAL card", mac=Disks(monkeypatch, CARD, CARD_2))
    assert "There are 2 of them" in r.errors[0] and out(r) == ["EOS_DIGITAL"]
    r = go(monkeypatch, tmp_path, "eject it", mac=Disks(monkeypatch, CARD, STICK))
    assert not r.mac.ran and "There are 2 of them" in r.errors[0]


def test_a_disk_in_use_stays_in_and_the_app_is_named(monkeypatch, tmp_path):
    held = {"Untitled": IN_USE.format("/Applications/Preview.app/Contents/MacOS/Preview")}
    r = go(monkeypatch, tmp_path, "eject my SD card", mac=Disks(monkeypatch, CARD, told=held))
    assert "in use by Preview" in r.errors[0] and "take it out" not in r.errors[0] and len(r.mac.ran) == 1
    r = go(monkeypatch, tmp_path, "eject my SD card", mac=Disks(monkeypatch, CARD, told={"Untitled": IN_USE.format("/bin/sleep")}))
    assert "is in use, so I left it in" in r.errors[0]
    r = go(monkeypatch, tmp_path, "eject my SD card", mac=Disks(monkeypatch, CARD, slow=("Untitled",)))
    assert "still busy" in r.errors[0]
    r = go(monkeypatch, tmp_path, "eject everything", mac=Disks(monkeypatch, CARD, STICK, told=held))
    assert "Ejected \u201cT7\u201d" in r.errors[0] and "\u201cUntitled\u201d is in use" in r.errors[0]


def test_a_dry_run_ejects_nothing(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "eject my SD card", mac=Disks(monkeypatch, CARD), mode="dry-run")
    assert not r.mac.ran and r.says == ["Would eject \u201cUntitled\u201d"]


def test_a_name_that_no_disk_has_is_not_taken(monkeypatch, tmp_path):
    mac = Disks(monkeypatch, CARD)
    with pytest.raises(DryRunOnly):  # the model would get it, and here there is none
        go(monkeypatch, tmp_path, "eject the tape", mac=mac)
    assert not mac.ran


def test_remove_the_card_may_be_a_web_page_s(monkeypatch, tmp_path):
    assert out(go(monkeypatch, tmp_path, "remove the card", mac=Disks(monkeypatch, CARD))) == ["Untitled"]
    mac = Disks(monkeypatch, STICK)
    with pytest.raises(DryRunOnly):
        go(monkeypatch, tmp_path, "remove the card", mac=mac)
    assert not mac.ran


@pytest.mark.parametrize("said, value, every", [("I'm about to pull my SD card, get it all set", "card", False), ("eject the SD card from my Canon camera", "card", False), ("mind ejecting my ssd real quick?", "drive", False), ("unmount both cards", "card", True), ("eject every connected device", "any", True), ("eject the drive and the SD card", "any", True)])
def test_the_ways_people_wrap_it(said, value, every):
    c = chores.asked(said)
    assert (c.kind, c.value, c.all) == ("eject", value, every)


@pytest.mark.parametrize(
    "said",
    ["format my SD card", "eject this window now", "copy the clips from my SD card and eject it", "disconnect Google Drive", "how do I eject my SD card", "is it safe to remove my SD card", "remove everything from my SD card", "get that off my SD card", "take all the stuff off the drive", "remove my credit card", "remove the Christmas card", "can I take my SD card out", "eject my SD card after the copy", "delete the photos on my SD card", "check my SD card", "disconnect the wifi", "don't eject my SD card"],
)
def test_other_requests_are_left_alone(said):
    assert chores.asked(said) is None


def rows():
    return [json.loads(line) for line in (DATA / "eject_wordings_dec28.jsonl").read_text().splitlines()]


def test_the_wordings_are_read():
    """By gemma4:26b. "Clear my SD card" and "drop it" are left out: they may mean erasing it."""
    wrong = []
    for r in rows():
        c = chores.asked(r["said"])
        c = c if c and c.kind == "eject" and c.value != "named" else None
        good = c is None if r["want"] == "none" else c and (c.all or c.value == "any" if r["want"] == "all" else c.value in (r["want"], "any"))
        good or wrong.append(r["said"])
    assert not wrong


@pytest.mark.parametrize("said", ["clear my SD card", "wipe the memory card", "drop my SD card", "discard my SD card", "free up my SD card", "clean my SD card"])
def test_what_may_mean_erasing_ejects_nothing(said):
    assert chores.asked(said) is None
