"""The template of the documents that Tantis makes (documents.py). The owner, 27 December, of the first one: "it looks pretty
bad in terms of formatting ... build a template that my model can use"."""

import re
import zipfile
from io import BytesIO
from xml.dom import minidom

import pytest
from PIL import Image

from tantis import documents as d
from tantis.brain import products as ps


def photo(w=300, h=400):
    out = BytesIO()
    Image.new("RGB", (w, h), "navy").save(out, "JPEG")
    return out.getvalue()


def made(tmp_path, doc, styles=d.STYLES, name="a.docx"):
    d.write(doc, tmp_path / name, styles)
    z = zipfile.ZipFile(tmp_path / name)
    parts = {n: z.read(n) for n in z.namelist()}
    for n, raw in parts.items():
        if n.endswith((".xml", ".rels")):
            minidom.parseString(raw)
    return {n: raw.decode() for n, raw in parts.items() if not n.endswith(".jpg")}, parts


def test_every_look_is_a_style(tmp_path):
    parts, _ = made(tmp_path, d.sample(photo()))
    text = parts["word/document.xml"]
    used = set(re.findall(r'<w:(?:pStyle|rStyle) w:val="(\w+)"', text + parts["word/footer1.xml"]))
    there = set(re.findall(r'w:styleId="(\w+)"', d.STYLES))
    assert used <= there and used >= d.NEEDED and not re.search(r"<w:(?:b|sz|color|rFonts)\b", text)  # so a changed style changes all of it
    named = " ".join(re.findall(r'<w:name w:val="([^"]+)"', d.STYLES))
    assert all(x in named for x in ("Card Name", "Card Price", "Under Heading", "Table Head", "Sale Price"))


def test_the_file_is_whole(tmp_path):
    parts, raw = made(tmp_path, d.Doc('A <"&> title', "x", [d.Cards([d.Card("One", photo=photo()), d.Card("Two\x00")])], "Source", "https://a.example/?a=1&b=2"))
    rels = parts["word/_rels/document.xml.rels"]
    assert set(re.findall(r'r:(?:embed|id)="(\w+)"', parts["word/document.xml"])) <= set(re.findall(r'Id="(\w+)"', rels)) and "a=1&amp;b=2" in rels
    assert 'compatibilityMode"' in parts["word/settings.xml"] and 'w:val="15"' in parts["word/settings.xml"] and "NUMPAGES" in parts["word/footer1.xml"]
    assert all(f"/{n}" in parts["[Content_Types].xml"] for n in raw if n.startswith("word/") and n.endswith(".xml") and "_rels" not in n)
    with pytest.raises(FileExistsError):
        d.write(d.Doc("x"), tmp_path / "a.docx")


def test_names_stand_on_one_line(tmp_path):
    text = made(tmp_path, d.Doc("x", "", [d.Cards([d.Card("Tall", photo=photo(100, 400)), d.Card("Wide", photo=photo(400, 100)), d.Card("None")], 3)]))[0]["word/document.xml"]
    photos, words = re.findall(r"<w:tr>.*?</w:tr>", text)
    assert photos.count("<w:drawing>") == 2 and "No photo" in photos and all(x in words and f">{x}<" not in photos for x in ("Tall", "Wide", "None"))
    assert text.count("CardPhoto") == 3 and '<w:keepNext/>' not in words  # a whole table that holds on to itself leaves page 1 empty


@pytest.mark.parametrize("doc", [d.Doc(""), d.Doc("x", "", [d.Cards([]), d.Table(["a"], []), d.Text("")]), d.Doc("x", "", [d.Table(["a", "b"], [["1", "2"]])])])
def test_little_or_nothing(tmp_path, doc):
    text = made(tmp_path, doc)[0]["word/document.xml"]
    assert re.search(r"</w:p><w:sectPr>", text)  # Word calls a document broken that ends on a table


# ------------------------------------------------------------------ the owner's own copy
def template(folder, change=lambda s: s, name=d.REPORT.template):
    d.write(d.sample(photo()), folder / name, change(d.STYLES))


def test_a_changed_template_is_used(tmp_path):
    assert d.styles_of(tmp_path) == d.STYLES
    template(tmp_path, lambda s: s.replace(d.ACCENT, "00AA55"))
    assert "00AA55" in (mine := d.styles_of(tmp_path)) and d.ACCENT not in mine
    assert "00AA55" in made(tmp_path, d.Doc("x"), mine, "b.docx")[0]["word/styles.xml"]


@pytest.mark.parametrize("change", [
    lambda s: s.replace('w:styleId="CardName"', 'w:styleId="Other"'), lambda s: s[:-40], lambda s: s.replace("?>\n", '?>\n<!DOCTYPE x [<!ENTITY a "b">]>', 1),
    lambda s: s + " " * 4_100_000,
])  # fmt: skip
def test_a_broken_template_is_not(tmp_path, change):
    template(tmp_path, change)
    assert d.styles_of(tmp_path) == d.STYLES


def test_what_is_no_document(tmp_path):
    (tmp_path / d.REPORT.template).write_text("not a zip")
    assert d.styles_of(tmp_path) == d.STYLES


# ------------------------------------------------------------------ how a list is laid out
def watch(name, i, price=400.0, **facts):
    return ps.Product(name, price, currency="USD", number=f"N{i}", facts={"dial": "Blue", "movement": "Light"} | facts, picture=photo())


def names(doc):
    return [(b.said, b.under) for b in doc.blocks if isinstance(b, d.Heading)]


def test_versions_of_one_model_stand_together():
    them = [watch("Dive", i, 300 + i, dial=c, **{"case width": f"{40 + i} mm"}) for i, c in enumerate(("Blue", "Red", "Green"))] + [watch("Air", 3), watch("Air", 4), watch("Land", 5), watch("Sea", 6, 900)]
    them[1].was = 350
    doc = ps.layout("Watches", ["About them."], ps.Listing("https://a.example/", "", "", them, 7), "today")
    assert doc.under == "7 versions of 4 models  \u00b7  $300 to $900  \u00b7  a.example"
    assert names(doc) == [("At a glance", ""), ("Dive", "3 versions  \u00b7  $300 to $302  \u00b7  Light"), ("Air", "2 versions  \u00b7  $400  \u00b7  Blue dial  \u00b7  Light"), ("One version each", "2 models  \u00b7  $400 to $900  \u00b7  Blue dial  \u00b7  Light")]
    [table] = [b for b in doc.blocks if isinstance(b, d.Table)]
    assert table.head == ["Name", "Versions", "Case width", "Price"] and table.rows[0] == ["Dive", "3", "40 to 42 mm", "$300 to $302"] and table.rows[3] == ["Sea", "1", "", "$900"]
    cards = [c for b in doc.blocks if isinstance(b, d.Cards) for c in b.cards]
    assert (cards[1].name, cards[1].price, cards[1].was, cards[1].lines) == ("N1", "$301", "$350", ["Red dial, 41 mm"])  # not what all of them have
    assert (cards[-1].name, cards[-1].lines) == ("Sea", ["N6"])


def test_by_maker():
    them = [ps.Product(n, picture=photo(400, 200)) for n in ("ARRI Alexa", "ARRI Mini", "ARRI 65", "Black Magic Ursa 1", "Black Magic Ursa 2", "Black Magic Pyxis", "Canon C70", "Canon C80", "Canon C50", "DJI Inspire")]
    doc = ps.layout("Cameras", [], ps.Listing("https://a.example/", "", "", them, 10, False), "today")
    assert [n for n, _ in names(doc)] == ["ARRI", "Black Magic", "Canon", "DJI"] and doc.under.startswith("10 in all")
    assert {b.across for b in doc.blocks if isinstance(b, d.Cards)} == {3}


@pytest.mark.parametrize("them", [[f"iPhone {i}" for i in range(11, 25)], [f"{x} Park" for x in "Acadia Arches Badlands Denali Zion Olympic Katmai Saguaro Congaree Redwood".split()]])
def test_no_groups_where_they_say_nothing(them):
    doc = ps.layout("x", [], ps.Listing("https://a.example/", "", "", [ps.Product(n, picture=photo()) for n in them], len(them), False), "today")
    assert names(doc) == [(f"All {len(them)}", "")] and [c.name for c in doc.blocks[-1].cards] == them


def test_white_around_a_photo_is_cut():
    img = Image.new("RGB", (400, 400), "white")
    img.paste("navy", (100, 50, 300, 350))
    out = BytesIO()
    img.save(out, "PNG")
    assert Image.open(BytesIO(ps.as_jpeg(out.getvalue()))).size == (208, 308)
    blank = BytesIO()
    Image.new("RGB", (400, 400), "white").save(blank, "PNG")
    assert Image.open(BytesIO(ps.as_jpeg(blank.getvalue()))).size == (400, 400)
