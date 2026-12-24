"""SD cards, USB sticks and external drives: finding them, and copying from them.

Nothing here writes to one of these disks, moves something off it or deletes
there: a card often holds the only copy of what was filmed.

  disks()               what is plugged in now
  choose(disks, said)   the one that "the SD card", "the Canon card" or "my USB drive" means
  made_by(top)          whose camera wrote a card, by its folders
  footage(disk, kind)   the clips and photos to copy, each with the files that belong to it
  on_day(clips, day)    those of one shoot: "today", "yesterday", "last", "thursday", "12-17"
  copy_one(...)         one file: whole under its name, or not there at all
"""

from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

VOLUMES = Path("/Volumes")
BLOCK = 8 * 1024 * 1024

# Cameras as people and speech recognition write them: the maker, a model, or both ("Sony FX3", "a7 iv", "X-T5").
_MARK = r"(?:[- ]?(?:mark |mk ?)?(?:i{1,3}|iv|vi{0,2}|[2-7])\b)?"
_SPOKEN = {
    "sony": ("sony(?: alpha)?|alpha", rf"(?:fs|fx)[- ]?\d{{1,2}}\b|(?:pxw|hxr|ilce|ilme)-?\w+|a[- ]?6[- ,]?\d{{3}}\b|a[- ]?(?:1|7|9|99)[- ]?[rsc]?{_MARK}\b|zv-?\s?(?:e-?\d{{1,2}}|1f?)\b|rx ?\d+\w*|nex[- ]?\d\w*|venice|burano"),
    "canon": ("canon(?: eos)?|eos", rf"r(?:1|3|5|6|7|8|10|50|100|p)(?: ?c\b)?{_MARK}\b|\d{{1,4}}d{_MARK}\b|m50{_MARK}\b|c(?:50|70|80|100|200|300|400|500|700){_MARK}\b|xf ?\d{{3}}|rebel(?: \w+)?"),
    "nikon": ("nikon", rf"z[- ]?(?:5|6|7|8|9|30|50|f|fc|r){_MARK}\b|d\d{{1,4}}s?\b"),
    "fuji": ("fuji(?:film)?", rf"x[- ]?(?:t|h|e|s|m|pro|a)[- ]?\d{{1,3}}s?{_MARK}\b|x[- ]?100\w{{0,2}}\b|gfx ?\d*\w*(?: ?eterna)?|eterna"),
    "panasonic": ("panasonic(?: lumix)?|lumix", rf"gh[- ]?\d\w?{_MARK}\b|s(?:1|5|9)[hrx]?{_MARK}x?\b|g9{_MARK}\b|eva[- ]?1|varicam"),
    "blackmagic": ("black ?magic", r"bmpcc\w*|pocket (?:cinema camera )?[46]k|ursa(?: mini)?"),
    "red": ("red (?=komodo|raptor|helium|gemini|monstro|epic|scarlet|digital)", r"komodo(?:-x)?|v?-?raptor"),
    "gopro": ("go ?pro", r"hero ?\d{1,2}"),
    "dji": ("dji", r"mavic(?: \w+)?|osmo(?: \w+)?|ronin 4d|drone"),
    "olympus": ("olympus|om system", r"om-?[15]\b|e-?m[- ]?\d{1,2}\b"),
    "leica": ("leica", r"sl[23]?|q[23]\b|m1[01]\b"),
    "other": ("pentax|hasselblad|sigma|ricoh|insta ?360|arri|z cam|kodak|samsung|casio|minolta|phase one", r"alexa(?: \w+)?"),
}  # fmt: skip
CAMERA = "(?:" + "|".join(rf"(?:{maker})(?:[- ]?(?:{model}))?|(?:{model})" for maker, model in _SPOKEN.values()) + ")"
CARD = r"(?:(?:micro[- ]?)?(?:s\.? ?d\.?|sdhc|sdxc|cd|cf|xqd|sxs|cfast|compact ?flash|cfexpress|cf ?express|memory|camera|camera's)(?: type [ab])?[- ]?cards?|sdcard)"  # "CD card" is how speech writes it
DRIVE = r"(?:(?:usb|thumb|flash|pen)[- ]?(?:drive|stick|key|disk)|external (?:hard )?(?:drive|disk|ssd)|portable (?:drive|ssd))"

# r3d: RED, and Nikon since the ZR. nev: Nikon. crm: Canon. braw: Blackmagic. insv: Insta360
VIDEOS = (
    "mp4",
    "mov",
    "m4v",
    "mxf",
    "mts",
    "m2ts",
    "avi",
    "mkv",
    "mpg",
    "mpeg",
    "3gp",
    "braw",
    "r3d",
    "nev",
    "crm",
    "insv",
    "360",
    "webm",
)
# Sony arw (sr2, srf, arq), Canon cr3 (cr2, crw), Nikon nef (nrw), Fujifilm raf, Panasonic rw2, Olympus and OM orf (ori), Leica dng and rwl,
# Pentax pef, Samsung srw, Sigma x3f, Hasselblad 3fr and fff, Phase One iiq, GoPro gpr
RAWS = (
    "arw",
    "sr2",
    "srf",
    "arq",
    "cr2",
    "cr3",
    "crw",
    "nef",
    "nrw",
    "raf",
    "dng",
    "rw2",
    "orf",
    "ori",
    "rwl",
    "pef",
    "srw",
    "x3f",
    "3fr",
    "fff",
    "iiq",
    "gpr",
)
# hif: HEIF as Sony, Canon, Nikon and Fujifilm write it
PICTURES = ("jpg", "jpeg", "heic", "heif", "hif", "png", "tif", "tiff", "insp", *RAWS)
SAME = ({"jpg", "jpeg"}, {"heic", "heif", "hif"}, {"tif", "tiff"}, {"mts", "m2ts"}, {"mpg", "mpeg"})
SOUNDS = ("wav", "mp3", "m4a", "aac", "aif", "aiff", "flac")
KINDS = {"video": VIDEOS, "picture": PICTURES, "raw": RAWS, "sound": SOUNDS, "media": VIDEOS + PICTURES, "item": ()}
# Small previews that cameras keep beside the real thing (Sony: M4ROOT/THMBNL, XDROOT/Thmbnl).
_PREVIEWS = re.compile(r"thmbnl|thumbs?|thumbnails?", re.I)
# Small copies of the clips (Sony: Sub, Panasonic: 100_PRXY). Only taken from a card with nothing else on it.
_PROXIES = re.compile(r"sub|prox(?:y|ies)|\d{3}_prxy", re.I)
# Canon: A001C001_261219XX_CANON_01P, .._01_Proxy, .._P, .._Proxy; Fujifilm's ETERNA: .._p
_PROXY_NAME = re.compile(r"_(?:\d\d_?)?(?:p|proxy)\Z", re.I)
# What a camera leaves at the top of its card for itself
_MARKS = re.compile(r"NIKON\d*\.DSC|AUTPRINT\.MRK", re.I)


def ends(kind: str) -> set[str]:
    """The file endings of a kind, or of several: "raw .jpg"."""
    out: set[str] = set()
    for word in kind.split():
        end = word.removeprefix(".")
        out |= next((s for s in SAME if end in s), {end}) if word != end else set(KINDS[word])
    return out


class CardError(Exception):
    """The message is for the user."""


@dataclass(frozen=True)
class Disk:
    path: Path
    card: bool  # a camera's card, not a stick or a drive
    outside: bool = False  # a card in a USB reader, or an SSD that a camera records on

    @property
    def name(self) -> str:
        return self.path.name


def _info(path: Path) -> dict:
    try:
        done = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", str(path)], capture_output=True, timeout=15)
        return plistlib.loads(done.stdout) if done.returncode == 0 else {}
    except (OSError, subprocess.TimeoutExpired, ValueError, plistlib.InvalidFileException):
        return {}


def _in(folder: Path) -> list[str]:
    try:
        return [n.lower() for n in os.listdir(folder)]
    except OSError:
        return []


# Folder names that only one maker uses, in DCIM.
_DCIM = (
    ("sony", r"\d{3}msdcf|\d{3}anv\d\d"), ("canon", r"\d{3}canon|\d{3}eos\w*|canonmsc|eosmisc"), ("nikon", r"\d{3}n(?:cd|d|z|ikon|c_)\w*|\d{3}nikon|nikon"),
    ("fuji", r"\d{3}_?fuji\w*"), ("panasonic", r"\d{3}_pana|\d{3}_prxy"), ("gopro", r"\d{3}gopro"), ("dji", r"\d{3}media|dji_\w+|\d{3}_?dji\w*"),
    ("olympus", r"\d{3}(?:olymp|omsys)"), ("leica", r"\d{3}_?leica"), ("other", r"\d{3}(?:pentx|_pentax|sigma|ricoh|hassl|casio|photo)|camera01"),
)  # fmt: skip


def made_by(top: Path) -> str:
    """Whose camera wrote this card (a key of `_SPOKEN`); "" when its folders do not tell.
    CFexpress and XQD cards have XDROOT or M4ROOT at the top, SD cards in PRIVATE."""
    root, private = _in(top), _in(top / "PRIVATE")
    if any(n.endswith((".rdm", ".rdc")) for n in root):
        return "red"
    if {"m4root", "xdroot", "bpav", "mp_root", "avf_info"} & {*root, *private} or "sony" in private:
        return "sony"
    if "xfvc" in root or "contents" in root and any(re.fullmatch(r"clips\d+", n) for n in _in(top / "CONTENTS")):
        return "canon"
    if "crm" in root and any(n.startswith("reel_") for n in _in(top / "CRM")):
        return "canon"
    if "dcim" in root:
        inside = _in(top / "DCIM")
        for maker, names in _DCIM:
            if any(re.fullmatch(names, n) for n in inside):
                return maker
    if "pana_grp" in private:
        return "panasonic"
    return "blackmagic" if any(n.endswith(".braw") and not n.startswith(".") for n in root) else ""


_NAMES = {"fuji": "Fujifilm", "gopro": "GoPro", "dji": "DJI", "red": "RED"}


def _used_in(top: Path, maker: str) -> bool:
    """A card that was in two cameras has the folders of both."""
    names = dict(_DCIM).get(maker)
    return names is not None and any(re.fullmatch(names, n) for n in _in(top / "DCIM"))


def maker_said(said: str) -> str:
    """The maker of the camera that is named in `said`; "" without one."""
    for maker, (brand, _) in _SPOKEN.items():
        if re.search(rf"\b(?:{brand})\b", said, re.I):
            return maker
    return next((maker for maker, (_, model) in _SPOKEN.items() if re.search(rf"\b(?:{model})", said, re.I)), "")


def disks() -> list[Disk]:
    """Removable and external disks; no disk images, network folders or parts of macOS."""
    found, there = [], []
    with suppress(OSError):
        there = [
            p
            for p in sorted(VOLUMES.iterdir())
            if not p.name.startswith(".") and not p.is_symlink() and os.path.ismount(p)
        ]
    if there:
        with ThreadPoolExecutor(min(8, len(there))) as pool:  # 0.1 s each
            told = list(pool.map(_info, there))
        for path, info in zip(there, told, strict=True):
            secure = info.get("BusProtocol") == "Secure Digital"
            away = (
                secure
                or info.get("RemovableMediaOrExternalDevice")
                or info.get("RemovableMedia")
                or info.get("Internal") is False
            )
            if not away or info.get("BusProtocol") == "Disk Image":
                continue
            card = secure or (path / "DCIM").is_dir() or (path / "PRIVATE").is_dir() or bool(made_by(path))
            found.append(Disk(path, card, card and not secure))
    return found


def choose(found: list[Disk], said: str) -> Disk:
    """`said`: the words for it, such as "Sony FS5 SD card"."""
    card = re.search(CARD, said, re.I) is not None
    what = "SD card" if card else "USB or external drive"
    fits = [d for d in found if d.card == card] or [d for d in found if d.outside and not card]
    if not fits:
        there = f" I only see {', '.join(chr(0x201C) + d.name + chr(0x201D) for d in found[:3])}." if found else ""
        raise CardError(
            f"I see no {what} on this Mac.{there} Take it out and put it in again, and wait until Finder shows it."
        )
    named = [d for d in fits if len(d.name) > 2 and re.search(rf"\b{re.escape(d.name)}\b", said, re.I)]
    if len(named) == 1:
        return named[0]
    if not named and (maker := maker_said(said)):
        theirs = [d for d in fits if made_by(d.path) == maker or _used_in(d.path, maker)]
        if len(theirs) == 1:
            return theirs[0]
        # "The Canon card", and only a Sony's is in. 100MEDIA is not only DJI's.
        if len(fits) == 1 and not theirs and (other := made_by(fits[0].path)) not in ("", "other", "dji"):
            raise CardError(
                f"The {what} that is in, \u201c{fits[0].name}\u201d, is from a camera by {_NAMES.get(other, other.title())}, not {_NAMES.get(maker, maker.title())}. Put the other one in, or say \u201cthe {what}\u201d for this one."
            )
    if len(fits) > 1:
        names = ", ".join(f"\u201c{d.name}\u201d" for d in fits[:4])
        raise CardError(
            f"There are {len(fits)} of them: {names}. Say the name with it, such as \u201cthe {fits[0].name} {'SD card' if card else 'USB drive'}\u201d."
        )
    return fits[0]


# What stands beside a clip or a photo under its name and belongs to it. Sony: Clip0001.MXF has Clip0001M01.XML
# (when and how it was filmed) and, on the FS7, R01.BIM; C0001.MP4 has C0001M01.XML. Canon: .XML (older ones .CIF,
# .CPF and .SIF too). Blackmagic: .sidecar. DJI: .SRT. A .WAV is a voice memo (Nikon, Sony, Canon) or the clip's
# own sound (GoPro). T01.JPG, S03.MP4, .THM, .LRV and .LRF are only previews.
_BESIDE = re.compile(r"(?:M\d\d\.XML|R\d\d\.BIM|\.(?:XML|CIF|CPF|SIF|SIDECAR|SRT|WAV|XMP|AAE))\Z", re.I)
# Folders a camera makes: what else is in them is its own bookkeeping.
_CAMERA = {
    "private",
    "dcim",
    "avf_info",
    "mp_root",
    "m4root",
    "xdroot",
    "bpav",
    "contents",
    "avchd",
    "misc",
    "xfvc",
    "pana_grp",
    "canonmsc",
}
_REEL = re.compile(r"reel_\d{4}", re.I)  # Canon: XFVC/REEL_0001, CRM/REEL_0001
# File names as cameras give them, capitals and small letters as they come from the camera.
_CAMERA_FILE = re.compile(
    r"(?:C\d{4}|[Cc]lip\d{4}|\d{8}_.+|[A-Z]\d{3}_?[A-Z]?\d{3,8}_\w+|\w+_FS\w*_\d{4}|\d{3}_\d{4}"  # Sony: C0001, Clip0001, A001C001_230101AB, 20260426_FX30_.., MAGE_FS7M2_0849; Blackmagic, RED, Canon: A001_11301533_C004, A001C001_261219XX_CANON
    r"|[A-Z]\d{3}C\d{3}|[A-Z]_?\d{4} ?C\d{4}_\w+"  # Panasonic's CINE Style; Fujifilm's ETERNA: A_0001C0005_240208_113020_3W200125
    r"|(?:IMG|DSC|MVI|MOV|SAM|DJI|VID|NZ\d|[A-Z]{2}\d|NIK)_\d{4}|_(?:MG_|DSC|DSF|IGP|SDI|IMG|MOV)\d{4}|MVI[SC]\d{4}"  # Canon, Nikon (its three letters can be changed), and all in Adobe RGB
    r"|(?:DSCF|DSCN|DSC0|DSC1|IMGP|CIMG|SDIM|PICT|GOPR)\d{4}|[A-Z]{2}\d{6}|[A-Z_]{3}\d{5}"  # Fujifilm DSCF0001, Sony DSC00001 and MAH00001, GoPro GX010001, Canon AA000101
    r"|[PLRB_][0-9A-C]\d{6}"  # Panasonic P1000001, Olympus P1010001, Leica L1000001, Ricoh R0000001, Hasselblad B0000001
    r"|(?:IMG|DJI|VID|PXL|LRV|PRO)_\d{4,}\w*|\d{5})(?: \d+)?"  # phones, DJI_20260101120000_0001_D, AVCHD 00001
)
_CAMERA_ENDS = {"mxf", "mts", "m2ts", "braw", "r3d", "nev", "crm", "insv", "hif", *RAWS}
_EXIF_DATE = re.compile(rb"((?:19|20)\d\d):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)\x00")
NIGHT = timedelta(hours=4)  # a shoot that ends at 2 in the morning belongs to the day before


@dataclass(frozen=True)
class Clip:
    """A video, a photo or another file, with what belongs to it."""

    main: Path
    name: Path  # below the folder it is copied into
    beside: list[Path] = field(default_factory=list)
    folder: bool = False  # a clip that is a folder: RED's .RDC, or one DNG for each frame

    def named(self, i: int) -> list[Path]:
        """Where `files` go, below the folder they are copied into. `i` is 2 or
        more when the name is taken: a clip and what belongs to it stay together."""
        names = [self.name, *(self.name.with_name(p.name) for p in self.beside)]
        if i < 2:
            return names
        if self.folder:
            top = self.name.parent
            return [top.with_name(f"{top.stem} {i}{top.suffix}") / n.name for n in names]
        stem = self.name.stem
        return [
            n.with_name(f"{stem} {i}{n.name[len(stem) :]}" if n.name.startswith(stem) else f"{n.stem} {i}{n.suffix}")
            for n in names
        ]

    @property
    def files(self) -> list[Path]:
        return [self.main, *self.beside]

    def at(self) -> datetime:
        """When it was filmed: as the camera wrote it down, else from the file."""
        for path in self.beside:
            if path.suffix.lower() == ".xml":
                with suppress(OSError, ValueError):
                    with open(path, "rb") as f:
                        if m := re.search(rb'<CreationDate value="(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)', f.read(8192)):
                            return datetime.fromisoformat(m[1].decode())
        if VOLUMES not in self.main.parents and self.main.suffix.lower().lstrip(".") in PICTURES:
            # On the Mac the file's own time may be that of the download. On a card it is the camera's.
            with suppress(OSError):
                with open(self.main, "rb") as f:
                    dates = []
                    for m in _EXIF_DATE.finditer(f.read(256 * 1024)):
                        with suppress(ValueError):
                            dates.append(datetime(*(int(n) for n in m.groups())))
                if dates:
                    return min(dates)  # the others say when it was edited
        info = self.main.stat()
        born = getattr(info, "st_birthtime", 0)
        return datetime.fromtimestamp(min(born, info.st_mtime) if born > 1e9 else info.st_mtime)

    def day(self) -> date:
        return (self.at() - NIGHT).date()


def is_camera_file(path: Path) -> bool:
    end = path.suffix.lower().lstrip(".")
    return end in _CAMERA_ENDS or end in VIDEOS + PICTURES and _CAMERA_FILE.fullmatch(path.stem) is not None


def _one_clip(here: Path, names: list[str]) -> bool:
    """A folder that is one clip: RED's A001_C001_1219AB.RDC, or a DNG for each
    frame (Blackmagic, Sigma, DJI)."""
    if here.suffix.lower() == ".rdc":
        return any(n.lower().endswith(".r3d") for n in names)
    frames = [n for n in names if n.lower().endswith(".dng")]
    return (
        len(frames) >= 10
        and all(re.search(r"[_.-]?\d{4,}\.dng$", n, re.I) and n[:4] == frames[0][:4] for n in frames)
        and all(n.startswith(here.name) for n in frames)
    )


def footage(top: Path, kind: str, stopped: Callable[[], bool] = lambda: False, deep: bool = True) -> list[Clip]:
    """What to copy from below `top`, oldest first. Videos and photos come side
    by side. "item" is every file but the camera's bookkeeping; "whole" is the
    disk as it is, in its folders. The small copies a camera makes of its clips
    come only when there is nothing else."""
    wanted = ends("media sound") if kind in ("item", "whole") else ends(kind)
    found: list[Clip] = []
    small: list[Clip] = []

    def refused(exc: OSError) -> None:
        if isinstance(exc, PermissionError) and Path(exc.filename or top) == top:
            raise CardError(
                f"macOS does not let QwenFall into \u201c{top.name}\u201d. Allow Removable Volumes for it in System Settings > Privacy & Security > Files and Folders."
            )

    for folder, folders, names in os.walk(top, onerror=refused):
        if stopped():
            break
        here = Path(folder)
        inside = here.relative_to(top)
        camera = any(part.lower() in _CAMERA or _REEL.fullmatch(part) for part in inside.parts)
        proxies = any(_PROXIES.fullmatch(part) for part in inside.parts)
        folders[:] = sorted(
            f for f in folders if not f.startswith(".") and (kind == "whole" or not _PREVIEWS.fullmatch(f))
        )
        if not deep:
            folders[:] = []
        names = sorted(n for n in names if not n.startswith(".") and (not os.path.islink(here / n) or os.path.exists(here / n)))
        if kind == "whole":
            found += [Clip(here / n, inside / n) for n in names]
            continue
        if here != top and _one_clip(here, names):
            folders[:] = []
            frame = ".r3d" if here.suffix.lower() == ".rdc" else ".dng"
            if "mp4" in wanted or kind.startswith(".") and frame[1:] in wanted:
                first = next(n for n in names if n.lower().endswith(frame))
                found.append(Clip(here / first, Path(here.name) / first, [here / n for n in names if n != first], True))
            continue
        media = [n for n in names if os.path.splitext(n)[1].lower().lstrip(".") in wanted]
        # Nikon: DSC_0001.NEV, .R3D or .MOV is the clip, and DSC_0001.MP4 its small copy
        raw = {
            os.path.splitext(n)[0].lower()
            for n in names
            if camera and n.lower().endswith((".nev", ".r3d", ".mov", ".crm"))
        }
        beside: dict[str, list[Path]] = {}
        used = set()
        if media:
            stems = {
                os.path.splitext(n)[0].lower(): n
                for n in sorted(media, key=lambda n: os.path.splitext(n)[1].lower().lstrip(".") in RAWS)
                if not n.lower().endswith(".wav")
            }  # a RAW's, before its JPEG's
            for n in names:
                if not (m := _BESIDE.search(n)):
                    continue
                start = n[: m.start()].lower()
                # Canon's older ones: AA0001.XML belongs to AA000101.MXF
                main = stems.get(start) or (
                    next((f for s, f in sorted(stems.items()) if re.fullmatch(rf"{re.escape(start)}\d\d", s)), None)
                    if camera and len(start) == 6
                    else None
                )
                if main and kind != "sound":
                    beside.setdefault(main, []).append(here / n)
                    used.add(n)
        for n in media:
            if n in used:
                continue
            stem, end = os.path.splitext(n)
            proxy = (
                proxies
                or camera
                and (
                    end.lower() == ".mp4"
                    and stem.lower() in raw
                    or end.lower().lstrip(".") in VIDEOS
                    and _PROXY_NAME.search(stem) is not None
                )
            )
            clip = Clip(here / n, inside / n if kind == "item" and not camera else Path(n), beside.get(n, []))
            (small if proxy else found).append(clip)
        if kind == "item" and not camera and not proxies:
            found += [
                Clip(here / n, inside / n)
                for n in names
                if n not in used and n not in media and not _MARKS.fullmatch(n)
            ]
    return sorted(found or small, key=lambda c: (c.main.stat().st_mtime, str(c.main)))


_WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def on_day(clips: list[Clip], day: str, now: datetime | None = None) -> list[Clip]:
    """The clips of one shoot."""
    today = ((now or datetime.now()) - NIGHT).date()
    days = [(c.day(), c) for c in clips]
    if day == "last":
        want = max((d for d, _ in days), default=today)
    elif day == "yesterday":
        want = today - timedelta(days=1)
    elif day in _WEEK:
        want = today - timedelta(days=(today.weekday() - _WEEK.index(day)) % 7)
    elif m := re.fullmatch(r"(?:(\d\d?)-)?(\d\d?)", day):  # "12-17", or "17": the last one there was
        want = max((d for d, _ in days if d.day == int(m[2]) and (not m[1] or d.month == int(m[1]))), default=None)
    else:
        want = today
    return [c for d, c in days if d == want]


def day_words(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B}"


def count_words(clips: list[Clip]) -> str:
    """ "6 clips", "1 clip and 3 photos", "12 files"."""
    kinds = ["mov" if c.folder else c.main.suffix.lower().lstrip(".") for c in clips]
    n = {"clip": sum(e in VIDEOS for e in kinds), "photo": sum(e in PICTURES for e in kinds)}
    n["file"] = len(kinds) - n["clip"] - n["photo"]
    return " and ".join(f"{k} {w}{'s' if k > 1 else ''}" for w, k in n.items() if k)


def size_words(size: int) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{max(1, round(size / 1e6))} MB"


def copy_one(source: Path, target: Path, stopped: Callable[[], bool], place: Callable[[Path, Path], None]) -> bool:
    """Written under a hidden name first; `place` gives it its own, and never
    replaces a file. False when it was stopped: then nothing is left of it."""
    if os.path.lexists(target):
        raise FileExistsError(17, "File exists", str(target))
    part = target.with_name(f".{target.name[:100]}.qwenfall-part")  # a name has room for 255, and an emoji counts twice
    part.unlink(missing_ok=True)
    try:
        size = 0
        with open(source, "rb") as read, open(part, "xb") as write:
            while block := read.read(BLOCK):
                if stopped():
                    return False
                write.write(block)
                size += len(block)
            write.flush()
            os.fsync(write.fileno())
        if size != source.stat().st_size:
            raise OSError(5, "the copy is not complete", str(source))
        with suppress(OSError):
            shutil.copystat(source, part)  # when it was filmed
        place(part, target)
        return True
    finally:
        part.unlink(missing_ok=True)
