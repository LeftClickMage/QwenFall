"""Photos and videos of each camera line: the folders and names its maker writes.

From the makers' manuals (Sony FS5, FX3, FX9; Canon C70, R5; Nikon Z9, ZR; Fujifilm X-H2S; Panasonic GH7), and
the owner's own Sony cards. No card but Sony's was at hand."""

import os
import sys
from datetime import datetime, timedelta

import pytest

from qwenfall import cards
from qwenfall.files import Files, FilesError, about_a_card, about_files, file_request

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Finder is on the Mac only")

NOW = datetime.now()
NOON = (NOW - cards.NIGHT).replace(hour=12, minute=0, second=0, microsecond=0)
CANON = "A001C001_261219XX_CANON"
ETERNA = "A_0001C0005_240208_113020_3W200125"


@pytest.fixture(autouse=True)
def one_day(monkeypatch):
    """The shoot's day is worked out once, above: a run that goes on past 4 in the morning is still on it."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(cards, "datetime", Clock)

# The card; whose it is; the clips and photos with what belongs to them. The rest is previews, small copies and bookkeeping.
CARDS = {
    "fs7": ("sony", "XDROOT/MEDIAPRO.XML XDROOT/CUEUP.XML XDROOT/Sub/Clip0001S03.MP4 XDROOT/Thmbnl/Clip0001T01.JPG",
        {"XDROOT/Clip/Clip0001.MXF": "Clip0001M01.XML Clip0001R01.BIM", "XDROOT/Clip/MAGE_FS7M2_0849.MXF": "MAGE_FS7M2_0849M01.XML MAGE_FS7M2_0849R01.BIM"}),
    "fx9, its proxy in PXROOT": ("sony", "XDROOT/MEDIAPRO.XML", {"XDROOT/Clip/D002C001_261219AB.MXF": "D002C001_261219ABM01.XML"}),
    "fx6 on sd": ("sony", "PRIVATE/XDROOT/Sub/A001C001_261219ABS03.MP4", {"PRIVATE/XDROOT/Clip/A001C001_261219AB.MXF": "A001C001_261219ABM01.XML"}),
    "fx3 on cfexpress": ("sony", "M4ROOT/MEDIAPRO.XML M4ROOT/STATUS.BIN M4ROOT/SUB/A001C001_230101ABS03.MP4 M4ROOT/THMBNL/A001C001_230101ABT01.JPG",
        {"M4ROOT/CLIP/A001C001_230101AB.MP4": "A001C001_230101ABM01.XML", "M4ROOT/CLIP/C0002.MP4": "C0002M01.XML", "DCIM/100MSDCF/DSC00001.ARW": "", "DCIM/100MSDCF/DSC00001.HIF": ""}),
    "a7": ("sony", "PRIVATE/M4ROOT/SUB/C0001S03.MP4 PRIVATE/M4ROOT/THMBNL/C0001T01.JPG PRIVATE/SONY/SONYCARD.IND AVF_INFO/AVIN0001.INT",
        {"PRIVATE/M4ROOT/CLIP/C0001.MP4": "C0001M01.XML", "DCIM/100MSDCF/DSC00001.ARW": "DSC00001.WAV", "DCIM/100MSDCF/DSC00001.JPG": "", "DCIM/100MSDCF/_DSC0002.ARW": ""}),
    "a6000": ("sony", "PRIVATE/AVCHD/BDMV/INDEX.BDM PRIVATE/AVCHD/BDMV/CLIPINF/00000.CPI MP_ROOT/100ANV01/MAH00001.THM",
        {"PRIVATE/AVCHD/BDMV/STREAM/00000.MTS": "", "MP_ROOT/100ANV01/MAH00001.MP4": "", "DCIM/10061219/DSC00001.ARW": "", "DCIM/10061219/DSC00001.JPG": ""}),
    "canon r5": ("canon", "DCIM/CANONMSC/M0100.CTG DCIM/100EOSR5/MVI_0003.THM",
        {"DCIM/100EOSR5/IMG_0001.CR3": "", "DCIM/100EOSR5/IMG_0001.JPG": "", "DCIM/100EOSR5/_MG_0002.HIF": "", "DCIM/100EOSR5/MVI_0003.MP4": "",
         "XFVC/REEL_0001/A001C001_261219AB_CANON.MP4": "", f"CRM/REEL_0001/{CANON}.CRM": ""}),
    "canon dslr": ("canon", "", {"DCIM/100CANON/IMG_0001.CR2": "", "DCIM/100CANON/MVI_0002.MOV": ""}),
    "canon c70": ("canon", f"CONTENTS/CLIPS001/INDEX.MIF CONTENTS/CLIPS001/{CANON}_01P.MXF CONTENTS/CLIPS001/{CANON}_Proxy.MXF",
        {f"CONTENTS/CLIPS001/{CANON}.MXF": f"{CANON}.XML", "DCIM/100_1219/MVI_0001.MP4": "", "DCIM/100_1219/IMG_0002.JPG": ""}),
    "canon c300": ("canon", "CONTENTS/CLIPS001/INDEX.MIF CONTENTS/CLIPS001/AA0001/AA0001.THM",
        {"CONTENTS/CLIPS001/AA0001/AA000101.MXF": "AA0001.CIF AA0001.XML AA000101.CPF AA000101.SIF"}),
    "nikon z9": ("nikon", "NIKON001.DSC DCIM/100NZ_9/DSC_0003.MP4 DCIM/100NZ_9/DSC_0004.MP4",
        {"DCIM/100NZ_9/DSC_0001.NEF": "DSC_0001.WAV", "DCIM/100NZ_9/DSC_0001.JPG": "", "DCIM/100NZ_9/_DSC0002.HIF": "", "DCIM/100NZ_9/DSC_0003.NEV": "", "DCIM/100NZ_9/DSC_0004.MOV": "", "DCIM/100NZ_9/DSC_0005.MP4": ""}),
    "nikon zr": ("nikon", "DCIM/100NZ_R/DSC_0001.MP4", {"DCIM/100NZ_R/DSC_0001.R3D": ""}),
    "fujifilm": ("fuji", "", {"DCIM/100_FUJI/DSCF0001.RAF": "", "DCIM/100_FUJI/DSCF0001.JPG": "", "DCIM/100_FUJI/_DSF0002.HIF": "", "DCIM/100_FUJI/DSCF0003.MOV": ""}),
    "fujifilm eterna": ("fuji", f"DCIM/100_FUJI/Proxy/{ETERNA}_p.MOV", {f"DCIM/100_FUJI/{ETERNA}.MOV": ""}),
    "panasonic": ("panasonic", "DCIM/100_PRXY/P1000002.MOV",
        {"DCIM/100_PANA/P1000001.RW2": "", "DCIM/100_PANA/P1000001.JPG": "", "DCIM/100_PANA/P1000002.MOV": "", "PRIVATE/PANA_GRP/001RAQAM/A001C001.MOV": ""}),
    "gopro": ("gopro", "DCIM/100GOPRO/GL010001.LRV DCIM/100GOPRO/GX010001.THM", {"DCIM/100GOPRO/GX010001.MP4": "GX010001.WAV", "DCIM/100GOPRO/GOPR0002.JPG": "", "DCIM/100GOPRO/GOPR0002.GPR": ""}),
    "dji": ("dji", "DCIM/100MEDIA/DJI_0001.LRF", {"DCIM/100MEDIA/DJI_0001.MP4": "DJI_0001.SRT", "DCIM/100MEDIA/DJI_0002.DNG": ""}),
    "olympus": ("olympus", "", {"DCIM/100OLYMP/P1010001.ORF": "", "DCIM/100OLYMP/P1010001.JPG": ""}),
    "blackmagic": ("blackmagic", "Proxy/A001_12191200_C001.mp4", {"A001_12191200_C001.braw": "A001_12191200_C001.sidecar"}),
    "red": ("red", "", {"A001_1219AB.RDM/A001_C001_1219CD.RDC/A001_C001_1219CD_001.R3D": "A001_C001_1219CD.RMD A001_C001_1219CD_002.R3D"}),
}  # fmt: skip
KINDS = {
    "fs7": "2 clips",
    "fx3 on cfexpress": "2 clips and 2 photos",
    "a7": "1 clip and 3 photos",
    "canon r5": "3 clips and 3 photos",
    "nikon z9": "3 clips and 3 photos",
    "fujifilm": "1 clip and 3 photos",
    "red": "1 clip",
}


def put(path, when=NOON, text=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text or str(path))
    os.utime(path, (when.timestamp(),) * 2)


def fill(top, camera, when=NOON):
    _, rest, clips = CARDS[camera]
    for name in rest.split():
        put(top / name, when)
    for name, beside in clips.items():
        put(top / name, when)
        for other in beside.split():
            put((top / name).with_name(other), when)
    return top


@pytest.fixture
def home(tmp_path):
    for name in ("Desktop", "Documents", "Downloads/Media"):
        (tmp_path / "home" / name).mkdir(parents=True)
    return (tmp_path / "home").resolve()


@pytest.fixture
def insert(tmp_path_factory, monkeypatch):
    volumes = tmp_path_factory.mktemp("Volumes").resolve()
    there = []
    monkeypatch.setattr(cards, "VOLUMES", volumes)
    monkeypatch.setattr(cards, "disks", lambda: there)

    def add(camera, name="Untitled", when=NOON):
        there.append(cards.Disk(fill(volumes / name, camera, when), True))
        return there[-1].path

    yield add


def do(home, text):
    steps = file_request(text, "Orion")
    assert steps, text
    work = Files(home, finder=lambda script: [])
    acts = []
    for step in steps:
        acts.append(work.look_up(step, False))
        work.carry_out(acts[-1])
    return acts[-1]


def tree(top):
    return {str(p.relative_to(top)) for p in top.rglob("*") if p.is_file()}


@pytest.mark.parametrize("camera", CARDS)
def test_what_is_copied_from_each_camera(home, insert, camera):
    maker, _, clips = CARDS[camera]
    top = insert(camera)
    before = tree(top)
    assert cards.made_by(top) == maker
    want = {str(c.name): sorted(p.name for p in c.beside) for c in cards.footage(top, "item")}
    inside = "A001_C001_1219CD.RDC/" if camera == "red" else ""
    assert want == {inside + name.rpartition("/")[2]: sorted(b.split()) for name, b in clips.items()}
    act = do(home, "Copy all the files from the SD card to media")
    assert tree(home / "Downloads/Media") == {
        inside + n.rpartition("/")[2] for name, b in clips.items() for n in (name, *b.split())
    }
    assert camera not in KINDS or act.words.startswith(f"Copied {KINDS[camera]} (")
    assert tree(top) == before
    with pytest.raises(FilesError, match="Media already has"):
        do(home, "Copy all the files from the SD card to media")


@pytest.mark.parametrize("camera", CARDS)
def test_their_names_are_known_on_the_mac(camera):
    """Without a card, today's shoot is looked for in Downloads by these names."""
    from pathlib import Path

    for name in CARDS[camera][2]:
        assert cards.is_camera_file(Path(name.rpartition("/")[2])), name


@pytest.mark.parametrize(
    "name",
    ["doc_2024.jpg", "May_2026.mp4", "logo2024.png", "trip.heic", "Plan1234.png", "final_0001.mov", "Screenshot 2026-12-19 at 1.00.png", "p1000001x.jpg", "C0000.MP4 Render.mov"],
)  # fmt: skip
def test_other_names_are_not(name):
    from pathlib import Path

    assert not cards.is_camera_file(Path(name))


@pytest.mark.parametrize(
    "camera, text, names",
    [
        ("a7", "Copy the photos from my Sony A7 IV to media", "DSC00001.ARW DSC00001.WAV DSC00001.JPG _DSC0002.ARW"),
        ("a7", "Copy only the RAWs from the SD card to media", "DSC00001.ARW DSC00001.WAV _DSC0002.ARW"),
        ("a7", "Copy all the JPEGs from the SD card to media", "DSC00001.JPG DSC00001.WAV"),
        ("a7", "Copy the raw files from my A7 card to media", "DSC00001.ARW DSC00001.WAV _DSC0002.ARW"),
        ("fs7", "Copy the raw files from my FS7 XQD card to media", "Clip0001.MXF Clip0001M01.XML Clip0001R01.BIM MAGE_FS7M2_0849.MXF MAGE_FS7M2_0849M01.XML MAGE_FS7M2_0849R01.BIM"),
        ("canon r5", "Get all the CR3s off my Canon R5 into media", "IMG_0001.CR3"),
        ("canon r5", "Copy the HEIF photos from the Canon card to media", "_MG_0002.HIF"),
        ("canon r5", "Copy the videos from my Canon EOS R5 Mark II card to media", f"MVI_0003.MP4 A001C001_261219AB_CANON.MP4 {CANON}.CRM"),
        ("nikon z9", "Copy the NEFs and JPEGs from my Nikon Z9 to media", "DSC_0001.NEF DSC_0001.WAV DSC_0001.JPG"),
        ("nikon z9", "Copy the videos from the Nikon card to media", "DSC_0003.NEV DSC_0004.MOV DSC_0005.MP4"),
        ("nikon z9", "Copy today's Nikon videos to media", "DSC_0003.NEV DSC_0004.MOV DSC_0005.MP4"),
        ("fujifilm", "Copy the raw photos and videos from my Fujifilm X-T5 SD card to media", "DSCF0001.RAF DSCF0003.MOV"),
        ("gopro", "Copy the videos from my camera to media", "GX010001.MP4 GX010001.WAV"),
    ],
)  # fmt: skip
def test_which_files(home, insert, camera, text, names):
    insert(camera)
    do(home, text)
    assert tree(home / "Downloads/Media") == set(names.split())


def test_a_raw_and_its_jpeg_keep_one_name(home, insert):
    """Another camera's IMG_0001.JPG is there: both get the 2, or no program takes them for one photo."""
    insert("canon r5")
    put(home / "Downloads/Media/IMG_0001.JPG", text="another camera's")
    do(home, "Copy the photos from the SD card to media")
    assert tree(home / "Downloads/Media") == {"IMG_0001.JPG", "IMG_0001 2.JPG", "IMG_0001 2.CR3", "_MG_0002.HIF"}
    with pytest.raises(FilesError, match="already has all 3"):  # once more: no "IMG_0001 3"
        do(home, "Copy the photos from the SD card to media")


def test_a_red_clip_that_is_there_already(home, insert):
    insert("red")
    put(home / "Downloads/Media/A001_C001_1219CD.RDC/A001_C001_1219CD_001.R3D", text="another")
    do(home, "Copy the videos from my RED Komodo card to media")
    assert tree(home / "Downloads/Media/A001_C001_1219CD 2.RDC") == {
        "A001_C001_1219CD_001.R3D",
        "A001_C001_1219CD_002.R3D",
        "A001_C001_1219CD.RMD",
    }


def test_frames_of_one_clip_stay_in_their_folder(home, insert):
    top = insert("blackmagic")
    for i in range(12):
        put(top / f"A001_C002/A001_C002_{i:06}.dng")
    act = do(home, "Copy the videos from the SD card to media")
    assert (
        act.words.startswith("Copied 2 clips (") and (home / "Downloads/Media/A001_C002/A001_C002_000011.dng").exists()
    )
    with pytest.raises(FilesError, match="There are no photos"):
        do(home, "Copy the photos from the SD card to media")


@pytest.mark.parametrize(
    "name", ["DCIM/100_PRXY/P1000002.MOV", "PRIVATE/M4ROOT/SUB/C0001S03.MP4", f"CONTENTS/CLIPS001/{CANON}_01P.MXF"]
)
def test_a_card_with_only_the_small_copies(home, insert, name):
    """Many cameras write them to the second card."""
    top = insert("olympus", "Second")
    put(top / name)
    do(home, "Copy the videos from the SD card to media")
    assert tree(home / "Downloads/Media") == {name.rpartition("/")[2]}


def test_the_card_of_which_camera(home, insert):
    sony, canon = insert("a7", "Untitled"), insert("canon r5", "Untitled 1")
    both = cards.disks()
    for said, path in {
        "Canon SD card": canon,
        "EOS R5 SD card": canon,
        "Sony FX3 SD card": sony,
        "a7 iv SD card": sony,
    }.items():
        assert cards.choose(both, said).path == path
    for said in ("SD card", "Nikon SD card"):
        with pytest.raises(cards.CardError, match="There are 2"):
            cards.choose(both, said)
    do(home, "Copy today's Canon videos to media")
    assert "MVI_0003.MP4" in tree(home / "Downloads/Media") and "C0001.MP4" not in tree(home / "Downloads/Media")


def test_the_card_of_another_camera_is_not_taken_for_it(home, insert):
    top = insert("a7")
    for text in ("Copy the photos from the Canon card to media", "Copy today's Canon photos to media"):
        with pytest.raises(FilesError, match="from a camera by Sony, not Canon"):
            do(home, text)
    assert not tree(home / "Downloads/Media")
    put(top / "DCIM/100CANON/IMG_0007.CR3")  # it was in both
    do(home, "Copy the CR3s from the Canon card to media")
    assert tree(home / "Downloads/Media") == {"IMG_0007.CR3"}


def test_a_card_in_a_usb_reader_is_a_card(insert, monkeypatch):
    """An XQD or CFexpress card has no DCIM or PRIVATE at its top, and no Mac has a slot for it."""
    real = {c: insert(c, c.replace(" ", "")) for c in ("fs7", "fx3 on cfexpress", "canon c70", "red", "blackmagic")}
    plain = cards.VOLUMES / "Stick"
    for name in ("Contents/notes.txt", "CRM/customers.csv", "Sub/a.txt"):
        put(plain / name)
    monkeypatch.undo()
    monkeypatch.setattr(cards, "VOLUMES", plain.parent)
    monkeypatch.setattr(cards.os.path, "ismount", lambda path: True)
    monkeypatch.setattr(cards, "_info", lambda path: {"BusProtocol": "USB", "Internal": False})
    found = {d.path: d for d in cards.disks()}
    assert all(found[p].card and found[p].outside for p in real.values()) and not found[plain].card
    assert (
        cards.choose([found[real["blackmagic"]]], "external SSD").path == real["blackmagic"]
    )  # it may be called either


def test_a_photo_on_the_mac_is_as_old_as_it_says(home, monkeypatch):
    """A photo that was downloaded today was not taken today."""
    monkeypatch.setattr(cards, "disks", lambda: [])
    old = NOON - timedelta(days=9)
    for name, day in (("IMG_0001.CR3", old), ("DSC_0002.NEF", NOON), ("DSCF0003.RAF", None)):
        path = home / "Downloads" / name
        put(path)
        if day:  # when it was edited, then when it was taken
            path.write_bytes(
                b"II*\0"
                + bytes(200)
                + f"{NOON:%Y:%m:%d %H:%M:%S}\0xx{day:%Y:%m:%d %H:%M:%S}\0".encode()
                + bytes(50)
                + b"0000:00:00 00:00:00\0"
            )
    do(home, "Move all the photos from today's shoot into the media folder")
    assert tree(home / "Downloads/Media") == {"DSC_0002.NEF", "DSCF0003.RAF"}


@pytest.mark.parametrize(
    "text, names",
    [
        ("Move the ARW files from Downloads to media", {"a.ARW"}),
        ("Move all the raw photos from Downloads to media", {"a.ARW", "b.CR3", "c.NEF", "d.RAF"}),
        ("Move all the photos from Downloads to media", {"a.ARW", "b.CR3", "c.NEF", "d.RAF", "e.HIF", "f.JPG"}),
        ("Move the HEIF photos from Downloads to media", {"e.HIF"}),
        ("Move all the JPEG photos from Downloads to media", {"f.JPG"}),
        ("Move all the videos from Downloads to media", {"g.NEV", "h.braw", "i.MXF"}),
    ],
)
def test_the_same_kinds_in_downloads(home, text, names):
    for name in ("a.ARW", "b.CR3", "c.NEF", "d.RAF", "e.HIF", "f.JPG", "g.NEV", "h.braw", "i.MXF", "j.txt"):
        put(home / "Downloads" / name)
    do(home, text)
    assert tree(home / "Downloads/Media") == names


@pytest.mark.parametrize(
    "text",
    ["Take a picture with my Canon", "Find my Canon camera manual", "How do I format my Sony card", "Put the photos on my camera", "Copy the red card to media",
     "Copy the card from my wallet", "Play a video about the Sony A7 IV", "Search for a Nikon Z8 SD card on Amazon", "Compare the Canon R5 and the Sony A7 IV"],
)  # fmt: skip
def test_not_a_card(text):
    assert file_request(text, "Orion") is None and not about_a_card(text), about_files(text)


def test_nothing_is_deleted_from_a_camera():
    assert file_request("Delete the photos from my Canon", "Orion")[0].do == "refuse"


def test_reading_the_words_stays_fast():
    import timeit

    files = sys.modules["qwenfall.files"]
    assert (
        timeit.timeit(
            lambda: files._card_said(
                "Copy all the photos and videos from my Canon EOS R5 Mark II card into a new folder called Beach in downloads"
            ),
            number=50,
        )
        < 1
    )
