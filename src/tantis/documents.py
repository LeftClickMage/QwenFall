"""The templates for documents that Tantis makes itself.

27 December, the owner of the first one: "it looks pretty bad in terms of formatting ... build a template that my model can
use". So nothing that writes content (a model, products.py) says how anything looks. It fills a `Doc` with blocks, and this
puts them into named Word styles. There are five forms, and they do not look alike:

  REPORT    to look things up in: findings in a box, sections, tables, lists with photos and prices
  SUMMARY   one page: the short answer, a few figures, the points that matter
  OUTLINE   a skeleton: I., A., 1., in a few words each
  REVIEW    it judges: the verdict, strengths beside weaknesses, each side of it in detail
  PAPER     to be handed in: Times New Roman, abstract, numbered sections, a running title, references

Whoever wants another look opens "Tantis Report Template.docx" (or Summary, or Research Paper) in Documents, changes its
styles in Word and saves it: the next documents take them from there (`styles_of`).

    write(Doc("Title", "62 watches, $360 to $2,795", [Text("..."), Table(...), Heading("Dive", "14 versions"), Cards([...])]), path)
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from xml.dom import minidom

from PIL import Image

WIDE = 10_080  # of the text: 7 inches, in twentieths of a point
INCH = 914_400  # as drawings count
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
DRAWN = (
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    ' xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"'
)
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"


# ------------------------------------------------------------------ what a document is made of
@dataclass
class Text:
    said: str
    style: str = "Normal"  # Normal, Note, Answer, Abstract, Reference
    link: str = ""  # an address that stands in it


@dataclass
class Heading:
    said: str
    under: str = ""  # one quiet line: "14 versions, $360 to $550"
    level: int = 1
    style: str = ""  # another one than Heading 1 or 2


@dataclass
class Card:
    name: str
    lines: list[str] = field(default_factory=list)
    price: str = ""
    was: str = ""  # before a sale
    photo: bytes = b""  # JPEG
    number: str = ""  # for who cannot see the photo


@dataclass
class Cards:
    cards: list[Card]
    across: int = 3


@dataclass
class Table:
    head: list[str]
    rows: list[list[str]]
    right: tuple[int, ...] = ()  # columns with numbers
    widths: tuple[int, ...] = ()  # shares; the same for all when left out


@dataclass
class Points:
    """A list with dots: (its first words in bold, the rest)."""

    points: list[tuple[str, str]]
    style: str = "Point"


@dataclass
class Levels:
    """An outline: (0, 1 or 2; its words)."""

    lines: list[tuple[int, str]]


@dataclass
class Sides:
    """Strengths beside weaknesses."""

    left: tuple[str, list[str]]
    right: tuple[str, list[str]]


@dataclass
class Box:
    """What one reads first."""

    said: str
    inside: list  # Text and Points


@dataclass
class Figures:
    """Up to four numbers that say much: ("6 hours", "before bed is still too late")."""

    figures: list[tuple[str, str]]


@dataclass
class Source:
    n: int
    title: str
    more: str  # "nasa.gov, July 10, 2025"
    url: str = ""


@dataclass
class Doc:
    title: str
    under: str = ""
    blocks: list = field(default_factory=list)
    source: str = ""  # "Source: citizenwatch.com, read on December 27, 2026."
    link: str = ""


# ------------------------------------------------------------------ how it looks
INK, QUIET, ACCENT, SALE, LINE, SHADE, TEAL, GREEN, PLUM = "1F2937", "6B7280", "1F3A5F", "B42318", "D9DEE5", "F3F5F8", "0F766E", "2E6B3E", "5B2A4E"


def _style(key: str, name: str, para: str, run: str, more: str = "", kind: str = "paragraph", base: str = "Normal") -> str:
    on = "" if key == "Normal" or kind == "character" else f'<w:basedOn w:val="{base}"/>'
    default = ' w:default="1"' if key == "Normal" else ""
    body = f"<w:pPr>{para}</w:pPr>" if kind == "paragraph" else ""
    return f'<w:style w:type="{kind}"{default} w:styleId="{key}"><w:name w:val="{name}"/>{on}{more}<w:qFormat/>{body}<w:rPr>{run}</w:rPr></w:style>'


def _look(size: float, color: str = "", bold: bool = False) -> str:
    return ("<w:b/>" if bold else "") + (f'<w:color w:val="{color}"/>' if color else "") + f'<w:sz w:val="{round(size * 2)}"/><w:szCs w:val="{round(size * 2)}"/>'


def _gap(before: int, after: int, line: int = 240) -> str:
    return f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>'


_RULE = f'<w:pBdr><w:bottom w:val="single" w:sz="8" w:space="8" w:color="{ACCENT}"/></w:pBdr>'


def _sheet(font: str, styles: list[str]) -> str:
    fonts = " ".join(f'w:{x}="{font}"' for x in ("ascii", "hAnsi", "eastAsia", "cs"))
    return f'{HEAD}<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts {fonts}/><w:lang w:val="en-US"/></w:rPr></w:rPrDefault></w:docDefaults>{"".join(styles)}</w:styles>'


_LINK = _style("Hyperlink", "Hyperlink", "", '<w:color w:val="0563C1"/><w:u w:val="single"/>', kind="character")
_LEAD = _style("Lead", "Lead Words", "", "<w:b/>", kind="character")
_CITED = _style("Cite", "Citation", "", f'<w:color w:val="{QUIET}"/><w:vertAlign w:val="superscript"/>', kind="character")
STYLES = _sheet("Calibri", [
    _style("Normal", "Normal", _gap(0, 140, 283), _look(11, INK)),
    _style("Title", "Title", "<w:keepNext/>" + _gap(0, 20), _look(26, ACCENT, True)),
    _style("Subtitle", "Subtitle", _RULE + _gap(0, 220), _look(12, QUIET)),
    _style("Heading1", "heading 1", "<w:keepNext/>" + _gap(320, 100) + '<w:outlineLvl w:val="0"/>', _look(17, ACCENT, True)),
    _style("Heading2", "heading 2", "<w:keepNext/>" + _gap(300, 0) + '<w:outlineLvl w:val="1"/>', _look(14, ACCENT, True)),
    _style("Under", "Under Heading", "<w:keepNext/>" + _gap(0, 100), _look(10, QUIET)),
    _style("Note", "Note", _gap(60, 140, 264), "<w:i/>" + _look(10, QUIET)),
    _style("CardPhoto", "Card Photo", "<w:keepNext/>" + _gap(140, 0) + '<w:jc w:val="center"/>', _look(9, QUIET)),
    _style("CardName", "Card Name", "<w:keepLines/>" + _gap(40, 0) + '<w:jc w:val="center"/>', _look(10.5, INK, True)),
    _style("CardPrice", "Card Price", "<w:keepLines/>" + _gap(10, 0) + '<w:jc w:val="center"/>', _look(11, INK, True)),
    _style("CardDetail", "Card Detail", "<w:keepLines/>" + _gap(10, 0) + '<w:jc w:val="center"/>', _look(9, QUIET)),
    _style("TableHead", "Table Head", "<w:keepNext/>" + _gap(30, 30), _look(9.5, ACCENT, True)),
    _style("TableText", "Table Text", _gap(18, 18), _look(10, INK)),
    _style("Footer", "footer", '<w:tabs><w:tab w:val="right" w:pos="10080"/></w:tabs>' + _gap(0, 0), _look(9, QUIET)),
    _style("Sale", "Sale Price", "", f'<w:color w:val="{SALE}"/>', kind="character"),
    _style("OldPrice", "Old Price", "", f'<w:b w:val="0"/><w:strike/><w:color w:val="{QUIET}"/><w:sz w:val="19"/>', kind="character"),
    _style("Point", "Point", _gap(0, 80, 276) + '<w:ind w:left="360" w:hanging="260"/>', _look(11, INK)),
    _style("BoxHead", "Box Heading", "<w:keepNext/>" + _gap(80, 60), _look(12, ACCENT, True)),
    _style("BoxPoint", "Box Point", _gap(0, 70, 264) + '<w:ind w:left="280" w:hanging="260"/>', _look(11, INK)),
    _style("Source", "Source", "<w:keepLines/>" + _gap(0, 50) + '<w:ind w:left="360" w:hanging="360"/>', _look(9.5, INK)),
    _LINK, _LEAD, _CITED,
])  # fmt: skip
SUMMARY_STYLES = _sheet("Calibri", [
    _style("Normal", "Normal", _gap(0, 120, 276), _look(11, INK)),
    _style("Title", "Title", "<w:keepNext/>" + _gap(0, 40), _look(24, INK, True)),
    _style("Subtitle", "Subtitle", _gap(0, 220), _look(10.5, QUIET)),
    _style("Answer", "Short Answer", f'<w:pBdr><w:left w:val="single" w:sz="24" w:space="12" w:color="{TEAL}"/></w:pBdr>' + _gap(0, 0, 288) + '<w:ind w:left="280"/>', _look(13.5, INK)),
    _style("Heading1", "heading 1", "<w:keepNext/>" + _gap(300, 100) + '<w:outlineLvl w:val="0"/>', _look(13, TEAL, True)),
    _style("Under", "Under Heading", "<w:keepNext/>" + _gap(0, 100), _look(10, QUIET)),
    _style("Point", "Point", "<w:keepLines/>" + _gap(0, 100, 268) + '<w:ind w:left="300" w:hanging="260"/>', _look(11, INK)),
    _style("Figure", "Figure", "<w:keepNext/>" + _gap(60, 0), _look(20, TEAL, True)),
    _style("FigureText", "Figure Text", _gap(0, 60, 250), _look(9.5, QUIET)),
    _style("Note", "Note", _gap(60, 100, 264), "<w:i/>" + _look(9.5, QUIET)),
    _style("Source", "Source", "<w:keepLines/>" + _gap(0, 30) + '<w:ind w:left="300" w:hanging="300"/>', _look(9, QUIET)),
    _style("Footer", "footer", '<w:tabs><w:tab w:val="right" w:pos="9360"/></w:tabs>' + _gap(0, 0), _look(9, QUIET)),
    _LINK, _LEAD, _CITED,
])  # fmt: skip
OUTLINE_STYLES = _sheet("Calibri", [
    _style("Normal", "Normal", _gap(0, 100, 264), _look(11, INK)),
    _style("Title", "Title", "<w:keepNext/>" + _gap(0, 40), _look(22, INK, True)),
    _style("Subtitle", "Subtitle", f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="8" w:color="{LINE}"/></w:pBdr>' + _gap(0, 160), _look(10.5, QUIET)),
    _style("Level1", "Outline 1", "<w:keepNext/>" + _gap(220, 60) + '<w:ind w:left="500" w:hanging="500"/><w:outlineLvl w:val="0"/>', _look(13, INK, True)),
    _style("Level2", "Outline 2", "<w:keepLines/>" + _gap(0, 50, 259) + '<w:ind w:left="920" w:hanging="380"/>', _look(11, INK)),
    _style("Level3", "Outline 3", "<w:keepLines/>" + _gap(0, 40, 259) + '<w:ind w:left="1300" w:hanging="340"/>', _look(10.5, QUIET)),
    _style("Heading1", "heading 1", "<w:keepNext/>" + _gap(300, 80), _look(11, INK, True)),
    _style("Source", "Source", "<w:keepLines/>" + _gap(0, 30) + '<w:ind w:left="300" w:hanging="300"/>', _look(9, QUIET)),
    _style("Footer", "footer", '<w:tabs><w:tab w:val="right" w:pos="9360"/></w:tabs>' + _gap(0, 0), _look(9, QUIET)),
    _LINK, _LEAD, _CITED,
])  # fmt: skip
REVIEW_STYLES = _sheet("Calibri", [
    _style("Normal", "Normal", _gap(0, 80, 264), _look(11, INK)),
    _style("Title", "Title", "<w:keepNext/>" + _gap(0, 40), _look(25, INK, True)),
    _style("Subtitle", "Subtitle", _gap(0, 160), _look(10.5, QUIET)),
    _style("BoxHead", "Box Heading", "<w:keepNext/>" + _gap(80, 60), _look(12, PLUM, True)),
    _style("Verdict", "Verdict", _gap(0, 100, 278), _look(12.5, INK)),
    _style("SideGood", "Strengths", "<w:keepNext/>" + _gap(80, 60), _look(12, GREEN, True)),
    _style("SideBad", "Weaknesses", "<w:keepNext/>" + _gap(80, 60), _look(12, SALE, True)),
    _style("SidePoint", "Side Point", _gap(0, 70, 259) + '<w:ind w:left="240" w:hanging="220"/>', _look(10.5, INK)),
    _style("Heading1", "heading 1", "<w:keepNext/>" + _gap(190, 40) + '<w:outlineLvl w:val="0"/>', _look(14, PLUM, True)),
    _style("Source", "Source", "<w:keepLines/>" + _gap(0, 20) + '<w:ind w:left="320" w:hanging="320"/>', _look(9, QUIET)),
    _style("Footer", "footer", '<w:tabs><w:tab w:val="right" w:pos="9840"/></w:tabs>' + _gap(0, 0), _look(9, QUIET)),
    _LINK, _LEAD, _CITED,
])  # fmt: skip
_BLACK = "000000"
PAPER_STYLES = _sheet("Times New Roman", [
    _style("Normal", "Normal", "<w:widowControl/>" + _gap(0, 0, 360) + '<w:ind w:firstLine="720"/><w:jc w:val="both"/>', _look(12, _BLACK)),
    _style("Title", "Title", _gap(480, 200, 288) + '<w:ind w:firstLine="0"/><w:jc w:val="center"/>', _look(17, _BLACK, True)),
    _style("Subtitle", "Subtitle", _gap(0, 480) + '<w:ind w:firstLine="0"/><w:jc w:val="center"/>', _look(12, _BLACK)),
    _style("AbstractHead", "Abstract Heading", "<w:keepNext/>" + _gap(0, 100) + '<w:ind w:firstLine="0"/><w:jc w:val="center"/>', _look(12, _BLACK, True)),
    _style("Abstract", "Abstract", _gap(0, 360, 264) + '<w:ind w:left="720" w:right="720" w:firstLine="0"/><w:jc w:val="both"/>', _look(11, _BLACK)),
    _style("Heading1", "heading 1", "<w:keepNext/>" + _gap(320, 120) + '<w:ind w:firstLine="0"/><w:jc w:val="left"/><w:outlineLvl w:val="0"/>', _look(13, _BLACK, True)),
    _style("RefHead", "References Heading", "<w:keepNext/>" + _gap(400, 160) + '<w:ind w:firstLine="0"/><w:jc w:val="center"/><w:outlineLvl w:val="0"/>', _look(13, _BLACK, True)),
    _style("Reference", "Reference", "<w:keepLines/><w:suppressAutoHyphens/>" + _gap(0, 100, 252) + '<w:ind w:left="567" w:hanging="567"/><w:jc w:val="left"/>', _look(11, _BLACK)),
    _style("Header", "header", '<w:tabs><w:tab w:val="right" w:pos="9360"/></w:tabs>' + _gap(0, 0) + '<w:ind w:firstLine="0"/><w:jc w:val="left"/>', _look(10.5, _BLACK)),
    _LINK,
])  # fmt: skip
NEEDED = {"Title", "Subtitle", "Heading1", "Heading2", "Under", "CardPhoto", "CardName", "CardPrice", "CardDetail", "TableHead", "TableText", "Point", "BoxHead", "BoxPoint", "Source"}


@dataclass(frozen=True)
class Form:
    template: str
    styles: str
    needed: frozenset[str]
    side: int  # margins, in twentieths of a point
    top: int
    accent: str = ACCENT  # the line beside a box
    paper: bool = False  # a running title above, citations in brackets

    @property
    def wide(self) -> int:
        return 12_240 - 2 * self.side


REPORT = Form("Tantis Report Template.docx", STYLES, frozenset(NEEDED), 1080, 1080)
SUMMARY = Form("Tantis Summary Template.docx", SUMMARY_STYLES, frozenset({"Title", "Subtitle", "Answer", "Heading1", "Point", "Figure", "FigureText", "Source"}), 1440, 1200)
OUTLINE = Form("Tantis Outline Template.docx", OUTLINE_STYLES, frozenset({"Title", "Subtitle", "Level1", "Level2", "Level3", "Source"}), 1440, 1200)
REVIEW = Form("Tantis Review Template.docx", REVIEW_STYLES, frozenset({"Title", "Subtitle", "BoxHead", "Verdict", "SideGood", "SideBad", "SidePoint", "Heading1", "Source"}), 1200, 1100, PLUM)
PAPER = Form("Tantis Research Paper Template.docx", PAPER_STYLES, frozenset({"Title", "Subtitle", "AbstractHead", "Abstract", "Heading1", "RefHead", "Reference", "Header"}), 1440, 1440, paper=True)

FORMS = (REPORT, SUMMARY, OUTLINE, REVIEW, PAPER)


def styles_of(folder: Path, form: Form = REPORT) -> str:
    """The styles of the user's own copy of the template in that folder; the built-in ones when there is none that works."""
    built_in = form.styles
    try:
        with zipfile.ZipFile(folder / form.template) as z:
            if z.getinfo("word/styles.xml").file_size > 4_000_000:
                return built_in
            said = z.read("word/styles.xml").decode("utf-8")
        there = set(re.findall(r'w:styleId="([^"]+)"', said))
        if "<!DOCTYPE" in said or "<!ENTITY" in said or not there >= form.needed:
            return built_in
        minidom.parseString(said)
        return said
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, Exception):  # noqa: BLE001 (a template never stops a document)
        return built_in


# ------------------------------------------------------------------ the pieces in Word's own words
def esc(text: str) -> str:
    text = re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", text)
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _run(text: str, style: str = "") -> str:
    look = f'<w:rPr><w:rStyle w:val="{style}"/></w:rPr>' if style else ""
    return f'<w:r>{look}<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'


def _cited(text: str) -> str:
    """The numbers of the sources small and raised; a click goes to the source."""
    out = []
    for piece in re.split(r"(\s*(?:\[\d{1,2}\])+)", text):
        if not re.fullmatch(r"\s*(?:\[\d{1,2}\])+", piece):
            out.append(_run(piece) if piece else "")
            continue
        for i, n in enumerate(re.findall(r"\d+", piece)):
            out.append((_run(",", "Cite") if i else "") + f'<w:hyperlink w:anchor="source{n}">{_run(n, "Cite")}</w:hyperlink>')
    return "".join(out)


def _points(block: Points, style: str) -> str:
    dot = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
    return "".join(_par((_run(lead + " ", "Lead") if lead else "") + _cited(said), style, dot) for lead, said in block.points)


def _box(block: Box, wide: int, accent: str) -> str:
    inner = _par(_run(block.said), "BoxHead") + "".join(_points(b, "BoxPoint") if isinstance(b, Points) else _par(_cited(b.said), b.style) for b in block.inside)
    side = "".join(f'<w:{x} w:w="{n}" w:type="dxa"/>' for x, n in (("top", 60), ("left", 200), ("bottom", 60), ("right", 200)))
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="{wide}" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar>{side}</w:tblCellMar></w:tblPr><w:tblGrid><w:gridCol w:w="{wide}"/></w:tblGrid>'
        f'<w:tr><w:trPr><w:cantSplit/></w:trPr><w:tc><w:tcPr><w:tcW w:w="{wide}" w:type="dxa"/><w:tcBorders><w:left w:val="single" w:sz="24" w:space="0" w:color="{accent}"/></w:tcBorders><w:shd w:val="clear" w:color="auto" w:fill="{SHADE}"/></w:tcPr>{inner}</w:tc></w:tr></w:tbl>'
    )


def _sides(block: Sides, wide: int) -> str:
    half = wide // 2
    cells = "".join(
        f'<w:tc><w:tcPr><w:tcW w:w="{half}" w:type="dxa"/></w:tcPr>{_par(_run(head), style)}{_points(Points([("", x) for x in said]), "SidePoint")}</w:tc>'
        for (head, said), style in ((block.left, "SideGood"), (block.right, "SideBad"))
    )
    lines = "".join(f'<w:{side} w:val="single" w:sz="6" w:space="0" w:color="{LINE}"/>' for side in ("top", "bottom", "insideV"))
    return _table([half, half], f"<w:tr>{cells}</w:tr>", lines)


def _figures(block: Figures, wide: int) -> str:
    each = wide // len(block.figures)
    cells = "".join(f'<w:tc><w:tcPr><w:tcW w:w="{each}" w:type="dxa"/></w:tcPr>{_par(_run(n), "Figure")}{_par(_cited(what), "FigureText")}</w:tc>' for n, what in block.figures)
    lines = "".join(f'<w:{side} w:val="single" w:sz="6" w:space="0" w:color="{LINE}"/>' for side in ("top", "bottom"))
    return _table([each] * len(block.figures), f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{cells}</w:tr>", lines)


def _source(s: Source, links: dict[str, str]) -> str:
    name = _run(s.title)
    if s.url:
        name = f'<w:hyperlink r:id="{links.setdefault(s.url, f"link{len(links) + 1}")}">{_run(s.title, "Hyperlink")}</w:hyperlink>'
    return _par(f'<w:bookmarkStart w:id="{s.n}" w:name="source{s.n}"/><w:bookmarkEnd w:id="{s.n}"/>' + _run(f"{s.n}.") + "<w:r><w:tab/></w:r>" + name + _run(f". {s.more}" if s.more else ""), "Source")


def _par(inner: str, style: str, more: str = "") -> str:
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{more}</w:pPr>{inner}</w:p>'


def _picture(n: int, card: Card, wide: float, high: float) -> str:
    w, h = Image.open(BytesIO(card.photo)).size
    by = min(wide / w, high / h)
    size, said = f'cx="{int(w * by * INCH)}" cy="{int(h * by * INCH)}"', esc(f"{card.name} {card.number}".strip())
    return (
        f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent {size}/><wp:docPr id="{n}" name="Photo {n}" descr="{said}"/>'
        f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="photo{n}.jpg"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="photo{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext {size}/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>"
    )


def _table(widths: list[int], rows: str, borders: str) -> str:
    grid = "".join(f'<w:gridCol w:w="{x}"/>' for x in widths)
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblBorders>{borders}</w:tblBorders><w:tblLayout w:type="fixed"/>'
        f'<w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>{grid}</w:tblGrid>{rows}</w:tbl>'
    )


def _cards(block: Cards, photos: dict[int, bytes], WIDE: int = WIDE) -> str:  # noqa: N803
    """A row of photos over a row of words, so that names stand on one line whatever the photos' shapes are."""
    cell, out = WIDE // block.across, []
    wide, tall = cell / 1440 - 0.2, 0.0
    for c in block.cards:
        if c.photo:
            w, h = Image.open(BytesIO(c.photo)).size
            tall = max(tall, min(1.45 if block.across > 3 else 1.6, h * wide / w))

    def one(inner: str, side: str, top: bool) -> str:
        return f'<w:tc><w:tcPr><w:tcW w:w="{cell}" w:type="dxa"/><w:vAlign w:val="{side}"/></w:tcPr>{inner or _par("", "CardPhoto" if top else "CardDetail")}</w:tc>'

    for i in range(0, len(block.cards), block.across):
        row: list[Card | None] = [*block.cards[i : i + block.across]]
        row += [None] * (block.across - len(row))
        above, below = [], []
        for c in row:
            if c is None:
                above.append(one("", "center", True))
                below.append(one("", "top", False))
                continue
            if c.photo:
                photos[n := len(photos) + 1] = c.photo
                above.append(one(_par(_picture(n, c, wide, tall), "CardPhoto"), "bottom", True))
            else:
                above.append(one(_par(_run("No photo") if tall else "", "CardPhoto"), "center", True))
            said = _par(_run(c.name), "CardName")
            if c.price:
                said += _par(_run(c.price, "Sale" if c.was else "") + (_run("  ") + _run(c.was, "OldPrice") if c.was else ""), "CardPrice")
            below.append(one(said + "".join(_par(_run(x), "CardDetail") for x in c.lines), "top", False))
        if tall:
            out.append(f"<w:tr><w:trPr><w:cantSplit/></w:trPr>{''.join(above)}</w:tr>")
        out.append(f'<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="700" w:hRule="atLeast"/></w:trPr>{"".join(below)}</w:tr>')
    return _table([cell] * block.across, "".join(out), "")


def _grid(block: Table, WIDE: int = WIDE) -> str:  # noqa: N803
    shares = block.widths or (1,) * len(block.head)
    widths = [WIDE * s // sum(shares) for s in shares]

    def row(cells: list[str], head: bool, odd: bool) -> str:
        shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{SHADE}"/>' if odd and not head else ""
        aside = '<w:jc w:val="right"/>'
        inner = "".join(
            f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shade}<w:vAlign w:val="center"/></w:tcPr>{_par(_cited(c), "TableHead" if head else "TableText", aside if i in block.right else "")}</w:tc>'
            for i, (w, c) in enumerate(zip(widths, cells, strict=True))
        )
        return f"<w:tr><w:trPr><w:cantSplit/>{'<w:tblHeader/>' if head else ''}</w:trPr>{inner}</w:tr>"

    rows = row(block.head, True, False) + "".join(row(r, False, i % 2 == 0) for i, r in enumerate(block.rows))
    return _table(widths, rows, "".join(f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="{LINE}"/>' for side in ("top", "bottom", "insideH")))


_STEPS = '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="multilevel"/>' + "".join(  # I., A., 1.
    f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{kind}"/><w:lvlText w:val="%{i + 1}."/><w:lvlJc w:val="left"/></w:lvl>' for i, kind in enumerate(("upperRoman", "upperLetter", "decimal"))
) + "</w:abstractNum>"  # fmt: skip


_HYPHENS = '<w:autoHyphenation/><w:consecutiveHyphenLimit w:val="1"/><w:hyphenationZone w:val="600"/><w:doNotHyphenateCaps/>'


def write(doc: Doc, path: Path, styles: str = "", form: Form = REPORT) -> None:
    """Never over a file that is there."""
    photos: dict[int, bytes] = {}
    links: dict[str, str] = {}  # address -> its number in the file
    body = [_par(_run(doc.title), "Title"), *([_par(_run(doc.under), "Subtitle")] if doc.under or not form.paper else [])]
    table = False
    for b in doc.blocks:
        was, table = table, True
        if (was or isinstance(b, Figures)) and isinstance(b, (Cards, Table, Box, Sides, Figures)):  # Word makes one of two tables that touch
            body.append(f'<w:p><w:pPr><w:pStyle w:val="Normal"/><w:spacing w:before="0" w:after="0" w:line="{240 if isinstance(b, Figures) else 160}" w:lineRule="exact"/></w:pPr></w:p>')
        if isinstance(b, Cards) and b.cards:
            body.append(_cards(b, photos, form.wide))
        elif isinstance(b, Table) and b.rows:
            body.append(_grid(b, form.wide))
        elif isinstance(b, Box) and not any(not isinstance(x, Text) or x.said.strip() for x in b.inside):
            continue  # nothing to say: no empty box
        elif isinstance(b, Box):
            body.append(_box(b, form.wide, form.accent))
        elif isinstance(b, Figures) and b.figures:
            body.append(_figures(b, form.wide))
        elif isinstance(b, Sides) and (b.left[1] or b.right[1]):
            body.append(_sides(b, form.wide))
        else:
            table = False
            if isinstance(b, Levels):
                body += [_par(_cited(said), f"Level{n + 1}", f'<w:numPr><w:ilvl w:val="{n}"/><w:numId w:val="2"/></w:numPr>') for n, said in b.lines]
            elif isinstance(b, Heading):
                body.append(_par(_run(b.said), b.style or f"Heading{b.level}"))
                if b.under:
                    body.append(_par(_run(b.under), "Under"))
            elif isinstance(b, Points):
                body.append(_points(b, b.style))
            elif isinstance(b, Source):
                body.append(_source(b, links))
            elif isinstance(b, Text) and b.said:
                space = '<w:spacing w:before="200"/>' if was and not form.paper else ""  # words right under a table need air
                inner = _run(b.said) if form.paper else _cited(b.said)
                if b.link and b.link in b.said:
                    before, _, after = b.said.partition(b.link)
                    inner = _run(before) + f'<w:hyperlink r:id="{links.setdefault(b.link, f"link{len(links) + 1}")}">{_run(b.link)}</w:hyperlink>' + _run(after)
                body.append(_par(inner, b.style, space))
    if doc.source or doc.link:
        link = f'<w:hyperlink r:id="{links.setdefault(doc.link, f"link{len(links) + 1}")}">{_run(doc.link, "Hyperlink")}</w:hyperlink>' if doc.link else ""
        body.append(_par(_run(doc.source + " ") + link, "Note", '<w:spacing w:before="300"/>'))
    elif table or not doc.blocks:
        body.append(_par("", "Normal"))  # a document does not end on a table

    def number(what: str) -> str:
        return f'<w:fldSimple w:instr=" {what} "><w:r><w:t>1</w:t></w:r></w:fldSimple>'

    kind = "header" if form.paper else "footer"
    if form.paper:  # a running title, from the second page on
        edge = _par(_run(doc.title if len(doc.title) <= 70 else doc.title.partition(":")[0][:70]) + "<w:r><w:tab/></w:r>" + number("PAGE"), "Header")
    else:
        edge = _par(_run(doc.title) + "<w:r><w:tab/></w:r>" + _run("Page ") + number("PAGE") + _run(" of ") + number("NUMPAGES"), "Footer")
    page = (
        f'<w:sectPr><w:{kind}Reference w:type="default" r:id="edge"/><w:pgSz w:w="12240" w:h="15840"/>'
        f'<w:pgMar w:top="{form.top}" w:right="{form.side}" w:bottom="{form.top - 80}" w:left="{form.side}" w:header="720" w:footer="560" w:gutter="0"/>{"<w:titlePg/>" if form.paper else ""}</w:sectPr>'
    )
    rels = [("styles", "styles", "styles.xml", ""), ("settings", "settings", "settings.xml", ""), ("numbering", "numbering", "numbering.xml", ""), ("edge", kind, f"{kind}1.xml", "")]
    rels += [(i, "hyperlink", esc(url), ' TargetMode="External"') for url, i in links.items()]
    rels += [(f"photo{n}", "image", f"media/photo{n}.jpg", "") for n in photos]
    of_word = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    parts = "".join(
        f'<Override PartName="/word/{n}.xml" ContentType="{of_word}.{k}+xml"/>'
        for n, k in (("document", "document.main"), ("styles", "styles"), ("settings", "settings"), ("numbering", "numbering"), (f"{kind}1", kind))
    )
    tag = "hdr" if form.paper else "ftr"
    files: dict[str, str | bytes] = {
        "[Content_Types].xml": f'{HEAD}<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        f'<Default Extension="jpg" ContentType="image/jpeg"/>{parts}<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": f'{HEAD}<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="doc" Type="{OFFICE}/officeDocument" Target="word/document.xml"/><Relationship Id="core" Type="{PACKAGE}/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        "docProps/core.xml": f'{HEAD}<cp:coreProperties xmlns:cp="{PACKAGE}/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{esc(doc.title)}</dc:title></cp:coreProperties>',
        "word/document.xml": f"{HEAD}<w:document {W} {DRAWN}><w:body>{''.join(body)}{page}</w:body></w:document>",
        "word/styles.xml": styles or form.styles,
        # Without this Word opens it in "Compatibility Mode".
        "word/settings.xml": f'{HEAD}<w:settings {W}>{_HYPHENS if form.paper else ""}<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>',
        # Dots; how far they stand in is up to the style.
        "word/numbering.xml": f'{HEAD}<w:numbering {W}><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="\u2022"/><w:lvlJc w:val="left"/></w:lvl></w:abstractNum>{_STEPS}<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num><w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num></w:numbering>',
        f"word/{kind}1.xml": f"{HEAD}<w:{tag} {W}>{edge}</w:{tag}>",
        "word/_rels/document.xml.rels": f'{HEAD}<Relationships xmlns="{PACKAGE}/relationships">'
        + "".join(f'<Relationship Id="{i}" Type="{OFFICE}/{k}" Target="{to}"{more}/>' for i, k, to, more in rels)
        + "</Relationships>",
        **{f"word/media/photo{n}.jpg": raw for n, raw in photos.items()},
    }
    with path.open("xb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


HOW = "To change how they look, change the styles here (Home, Styles Pane, then Modify Style) and save. Keep the file's name and leave it in Documents. The words here are only examples, and they are not used."


def sample(photo: bytes = b"", form: Form = REPORT) -> Doc:
    """What the template file shows: one of each block, and what to do with it."""
    source = Source(1, "Title of a page", "example.com, January 1, 2027", "https://example.com/")
    if form is SUMMARY:
        return Doc("Tantis Summary Template", "Summary  \u00b7  January 1, 2027  \u00b7  1 source", [
            Text(f"The short answer stands here, in two or three sentences. Tantis puts its summaries into the styles of this document. {HOW}", "Answer"),
            Figures([("6 hours", "a figure, and what it is"), ("40%", "another one"), ("1998", "a year works, too")]),
            Heading("Key points"), Points([("Lead words.", "What there is to know about it.[1]"), ("The styles.", "Title, Subtitle, Short Answer, Heading 1, Point, Lead Words, Figure, Figure Text, Citation and Source.")]),
            Heading("Sources"), source,
        ])  # fmt: skip
    if form is OUTLINE:
        return Doc("Tantis Outline Template", "Outline  \u00b7  January 1, 2027  \u00b7  1 source", [
            Levels([(0, "How to use this"), (1, f"Tantis puts its outlines into the styles of this document. {HOW}"), (1, "The styles are Title, Subtitle, Outline 1, Outline 2, Outline 3, Citation and Source"), (0, "A main point"), (1, "A point under it[1]"), (2, "A detail[1]"), (1, "Another one")]),
            Heading("Sources"), source,
        ])  # fmt: skip
    if form is REVIEW:
        return Doc("Tantis Review Template", "Review  \u00b7  January 1, 2027  \u00b7  1 source", [
            Box("Verdict", [Text("What one should think of it, in two or three sentences.", "Verdict")]),
            Sides(("Strengths", ["What is good about it[1]", "Another one"]), ("Weaknesses", ["What is not[1]"])),
            Heading("How to use this"), Text(f"Tantis puts its reviews into the styles of this document. {HOW}"), Text("The styles are Title, Subtitle, Box Heading, Verdict, Strengths, Weaknesses, Side Point, Heading 1, Normal, Citation and Source."),
            Heading("Sources"), source,
        ])  # fmt: skip
    if form is PAPER:
        return Doc("Tantis Research Paper Template", "January 1, 2027", [
            Heading("Abstract", style="AbstractHead"), Text(f"Tantis puts its research papers into the styles of this document. {HOW}", "Abstract"),
            Heading("1. Introduction"), Text("The styles are Title, Subtitle, Abstract Heading, Abstract, Heading 1, Normal, References Heading, Reference and Header [1]."), Text("A second paragraph begins like this one."),
            Heading("References", style="RefHead"), Text("[1]\tTitle of a page. example.com. January 1, 2027. https://example.com/", "Reference", "https://example.com/"),
        ])  # fmt: skip
    cards = [Card(f"Name of thing {i}", ["What sets it apart", "One more fact"], f"${i}20", "$150" if i == 1 else "", photo) for i in range(1, 5)]
    return Doc("Tantis Report Template", "The quiet line under the title: the date, how many, and where from", [
        Box("Key findings", [Points([("", "What one should know who reads nothing else.[1]"), ("", "Each finding is one sentence.")])]),
        Heading("How to use this"),
        Text(f"Tantis puts its reports and its lists of things into the styles of this document. {HOW}"),
        Text("The styles are Title, Subtitle, Heading 1, Heading 2, Under Heading, Normal, Point, Box Heading, Box Point, Note, Card Photo, Card Name, Card Price, Card Detail, Sale Price, Old Price, Table Head, Table Text, Citation and Source."),
        Points([("Lead words.", "A point of a list."), ("Another one.", "It has a number for its source.[1]")]),
        Heading("At a glance"),
        Table(["Name", "Versions", "Price"], [["First kind", "4", "$120 to $420"], ["Second kind", "1", "$95"], ["Third kind", "2", "$60 to $80"]], (1, 2), (5, 2, 3)),
        Heading("First kind", "4 versions, $120 to $420", 2),
        Cards(cards, 4),
        Text("A note: some may be missing.", "Note"),
        Heading("Sources"), source,
    ])  # fmt: skip
