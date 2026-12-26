"""A form that its site hides from accessibility, read from the picture.

25 December: on a Paycom page every form is marked `aria-hidden`. The browser told of its heading and its button, and of none
of its boxes, so "Everything is filled in" was said over a question that nobody had answered. The app reads the words of such
a picture (SightReader.swift); here they become the same controls that accessibility gives of other pages: boxes with a name
and what stands in them, lists, choices, boxes to tick, and texts. All of them say `seen`. Nothing here asks a model."""

from __future__ import annotations

import re
from io import BytesIO

from PIL import Image

INK, LINE = 22, 11  # how far a pixel is from what is around it, of 255, to be a letter or a mark, and a pale line around a box
_PLACEHOLDER = re.compile(r"[\Wx]*x{2,}[\Wx]*|[\W_]*(?:m{2}|d{2}|y{2,4})(?:[\W_]+(?:m{2}|d{2}|y{2,4}))*[\W_]*", re.I)
_DIAL = re.compile(r"\+ ?\d{1,3}\b[^\w(]*")  # the country, in front of the box for a phone number
_STAR = re.compile(r"\s*[*\u2731\uff0a\u2022]+[\W_]*$")


class Picture:
    """The pixels of a frame, by brightness."""

    def __init__(self, jpeg: bytes):
        with Image.open(BytesIO(jpeg)) as im:
            self.im = im.convert("L")
        self.width, self.height = self.im.size
        self.px = self.im.load()

    def ground(self, x0: int, y0: int, x1: int, y1: int) -> int:
        """The colour that most of this part has."""
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(self.width, x1), min(self.height, y1)
        if x1 <= x0 or y1 <= y0:
            return 255
        counts = self.im.crop((x0, y0, x1, y1)).histogram()
        rough = max(range(32), key=lambda i: sum(counts[8 * i : 8 * i + 8]))
        return max(range(8 * rough, 8 * rough + 8), key=lambda i: counts[i])

    def ink(self, x: int, y: int, ground: int, least: int = INK) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height and abs(self.px[x, y] - ground) > least

    def along(self, x: int, y: int, ground: int) -> tuple[int, int]:
        """The two ends of a level line through a point; it may be blurred over two rows."""
        on = lambda x: any(self.ink(x, r, ground, LINE) for r in (y, y - 1, y + 1))  # noqa: E731
        left = right = x
        while left > 0 and on(left - 1):
            left -= 1
        while right < self.width - 1 and on(right + 1):
            right += 1
        return left, right

    def side(self, x: int, y0: int, y1: int, ground: int) -> bool:
        """An upright line near x, over most of this height."""
        rows = range(y0, y1)
        return any(sum(self.ink(at, y, ground, LINE) for y in rows) >= 0.85 * len(rows) for at in range(x - 4, x + 5))

    def box(self, x: int, y: int, ground: int, most: int = 70) -> tuple[int, int, int, int] | None:
        """The outline around a point: left, top, right, bottom."""
        for foot in range(y + 3, y + most):
            if not self.ink(x, foot, ground, LINE):
                continue
            left, right = self.along(x, foot, ground)
            if right - left < 44:
                continue  # a letter
            long = min(44, 0.4 * (right - left))
            for head in range(y - 3, y - most, -1):
                # Its name may stand in the upper line, and cuts it.
                ends = [self.along(a, head, ground) for a in (left + 12, (left + right) // 2, right - 12) if self.ink(a, head, ground, LINE)]
                if any(r - l_ >= long and l_ >= left - 8 and r <= right + 8 and (r >= right - 16 or l_ <= left + 6) for l_, r in ends):  # not a line of letters
                    if foot - head < 16 or not all(self.side(a, head + 8, foot - 7, ground) for a in (left, right)):
                        return None
                    return left, head, right, foot
            return None
        return None

    def mark(self, x0: int, x1: int, y: int, ground: int) -> tuple[int, int, int, int, bool, bool] | None:
        """A ring or a square to press, the first one from the left in this strip: its place, whether it is round, and on.
        It stands free on both sides, where a letter has others beside it."""
        on = lambda x, y: self.ink(x, y, ground)  # noqa: E731
        for x in range(max(3, x0), min(self.width, x1 + 1)):
            for cy in (y, y - 1, y + 1, y - 2, y + 2, y - 3, y + 3):
                if not on(x, cy) or any(on(x - k, cy) for k in (1, 2, 3)):
                    continue
                for wide in range(10, 31):
                    if not on(x + wide - 1, cy) or any(on(x + wide - 1 + k, cy) for k in (1, 2, 3)):
                        continue
                    cx = x + wide // 2
                    for high in (wide, wide - 1, wide + 1, wide - 2, wide + 2):
                        for top in (cy - high // 2, cy - high // 2 - 1, cy - high // 2 + 1):
                            if on(cx, top) and on(cx, top + high - 1) and not on(cx, top - 1) and not on(cx, top + high) and (found := self._pressed(x, top, wide, high, ground)) is not None:
                                return x, top, wide, high, *found
        return None

    def _pressed(self, x: int, y: int, w: int, h: int, ground: int) -> tuple[bool, bool] | None:
        """Whether this is round, and whether it is on; None when it is neither a ring nor a square."""
        on = lambda c, r: self.ink(x + c, y + r, ground)  # noqa: E731
        if any(on(c, r) for c in (-3, -2, w + 1, w + 2) for r in range(h)):
            return None  # a part of a word
        edge = lambda k, at: any(at(k, d) for d in (0, 1))  # noqa: E731
        sides = [(w, lambda k, d: on(k, d)), (w, lambda k, d: on(k, h - 1 - d)), (h, lambda k, d: on(d, k)), (h, lambda k, d: on(w - 1 - d, k))]

        def closed(part: float) -> bool:
            """Every side has a line, over this part of its length."""
            return all(sum(edge(k, at) for k in range(round(part * long), long - round(part * long))) >= 0.92 * (long - 2 * round(part * long)) for long, at in sides)

        corner = [any(on(a + p, b + q) for p in (0, 1) for q in (0, 1)) for a in (0, w - 2) for b in (0, h - 2)]
        slant = [any(on(c + d, r + d * e) for d in (-1, 0, 1)) for c, r, e in ((round(0.16 * w), round(0.16 * h), 1), (round(0.84 * w) - 1, round(0.16 * h), -1), (round(0.16 * w), round(0.84 * h) - 1, -1), (round(0.84 * w) - 1, round(0.84 * h) - 1, 1))]
        square = closed(0.14) and sum(corner) >= 3
        if not square and not (closed(0.36) and sum(slant) == 4 and not on(0, 0) and not on(w - 1, 0) and not on(0, h - 1) and not on(w - 1, h - 1)):
            return None
        inner = [on(c, r) for c in range(round(0.38 * w), round(0.62 * w) + 1) for r in range(round(0.38 * h), round(0.62 * h) + 1)]
        full = sum(inner) / len(inner)
        between = sum((on(round(0.27 * w), h // 2), on(w - 1 - round(0.27 * w), h // 2), on(w // 2, round(0.27 * h)), on(w // 2, h - 1 - round(0.27 * h))))
        if not square and full < 0.2 and between >= 2 and w > 13:
            return None  # a thick letter
        return not square, full > 0.4

    def arrow(self, box: tuple[int, int, int, int], ground: int) -> bool:
        """The little arrow at the right end of a list."""
        left, top, right, foot = box
        y, cols, rows = (top + foot) // 2, set(), set()
        for x in range(max(left, right - 36), right - 5):
            for r in range(y - 9, y + 10):
                if self.ink(x, r, ground):
                    cols.add(x)
                    rows.add(r)
        if not cols:
            return False
        wide, high = max(cols) - min(cols) + 1, max(rows) - min(rows) + 1
        return 6 <= wide <= 18 and 3 <= high <= 12 and wide >= 1.25 * high and len(cols) == wide


def chunks(words: list[dict], pic: Picture | None = None) -> list[dict]:
    """The words of each line, cut where there is a wide gap or a mark to press: "Yes" and "No" are two things."""
    lines: dict[int, list[dict]] = {}
    for w in words:
        if all(isinstance(w.get(k), int) for k in ("x", "y", "w", "h")) and str(w.get("value") or "").strip():
            lines.setdefault(w.get("n") or 0, []).append(w)
    out = []
    for line in lines.values():
        line.sort(key=lambda w: w["x"])
        tall = sorted(w["h"] for w in line)[len(line) // 2]
        part: list[dict] = []
        for w in line:
            end = part[-1]["x"] + part[-1]["w"] if part else 0
            if part and (w["x"] - end > 1.1 * tall or pic is not None and _marked(pic, end, w, tall)):
                out.append(part)
                part = []
            part.append(w)
        out.append(part)
    return sorted((_joined(p) for p in out), key=lambda c: (c["y"], c["x"]))


def _marked(pic: Picture, end: int, word: dict, tall: int) -> bool:
    """A ring or a square stands between two words, or was read as the second one, or as its first letter: "O No"."""
    at = word["y"], word["y"] + word["h"]
    found = pic.mark(end + 1, word["x"] + round(0.9 * tall), sum(at) // 2, pic.ground(end - 20, at[0] - 4, word["x"] + word["w"] + 6, at[1] + 4))
    return found is not None and not _is_word(found, word)


def _is_word(mark: tuple, word: dict) -> bool:
    """ "to" is as wide as it is high, and its letters touch: it was a box to tick."""
    inside = min(mark[0] + mark[2], word["x"] + word["w"]) - max(mark[0], word["x"])
    return len(re.findall(r"[A-Za-z0-9]", str(word["value"]))) > 1 and inside > 0.7 * mark[2] and word["w"] < 1.6 * mark[2]


def _joined(words: list[dict]) -> dict:
    x, y = min(w["x"] for w in words), min(w["y"] for w in words)
    return {"text": re.sub(r"\b([Ll])inked[lI1|]n\b", r"\1inkedIn", " ".join(str(w["value"]).strip() for w in words)), "x": x, "y": y, "w": max(w["x"] + w["w"] for w in words) - x, "h": max(w["y"] + w["h"] for w in words) - y, "words": words}


def named(text: str) -> str:
    """The name of a box as it is written on the page. A red star in the line of the box is read as all sorts of things:
    "-Email Address *-", "Legal Last Name\\u1ecb\\u1eca\\u1ecb"."""
    text = re.sub(r"^[\W_]+", "", text)
    odd = re.search(r"(?<=[A-Za-z)?])[^\x00-\x7f][^A-Za-z]*\W*$|(?<=[a-z)?])i?[^\x00-\x7f]\S*$", text)
    star = odd is not None or _STAR.search(text) is not None
    text = re.sub(r"[\s_\-\u2013\u2014]+$", "", _STAR.sub("", text[: odd.start()] if odd else text))
    return text + (" *" if star and text else "")


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def controls_of(jpeg: bytes, words: list[dict], known: list[dict], left: int = 0, right: int = 1 << 30) -> list[dict]:
    """What the picture shows of a form between `left` and `right`, besides the `known` controls of the page."""
    pic = Picture(jpeg)
    lines = chunks(words, pic)
    if not lines:
        return []
    placed = [el for el in known if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h"))]
    front = [el for el in placed if el.get("layer") in ("dialog", "sheet")]
    layer = {}
    ground_of = lambda c: pic.ground(c["x"] - 6, c["y"] - 4, c["x"] + c["w"] + 6, c["y"] + c["h"] + 4)  # noqa: E731
    once = lambda c, text, els: any(_covers(el, c) and _says(el, text) for el in els)  # noqa: E731
    told = lambda c, els: once(c, c["text"], els) or len(c["words"]) > 1 and all(once(w, str(w["value"]), els) for w in c["words"])  # noqa: E731
    if front:  # the page behind it shows through beside it, darker
        layer = {"layer": front[-1]["layer"]}
        left, right = max(left, min(el["x"] for el in front) - 12), min(right, max(el["x"] + el["w"] for el in front) + 12)
        top, foot = min(el["y"] for el in front) - 12, max(el["y"] + el["h"] for el in front) + 12
        lines = [c for c in lines if top <= c["y"] and c["y"] + c["h"] <= foot]
        own = sorted(ground_of(c) for c in lines if told(c, [el for el in front if el.get("role") in ("AXStaticText", "AXHeading")]))
        if own:
            lines = [c for c in lines if abs(ground_of(c) - own[len(own) // 2]) <= 14 or pic.box(c["x"] - 3, c["y"] + c["h"] // 2, ground_of(c)) is not None]
    lines = [c for c in lines if left <= c["x"] and c["x"] + c["w"] <= right and not told(c, front or placed)]

    out: list[dict] = []
    boxes: dict[tuple, dict] = {}
    plain: list[dict] = []  # what is neither in a box nor beside a mark
    grounds = {id(c): ground_of(c) for c in lines}
    for c in lines:
        ground, mid, tall = grounds[id(c)], c["y"] + c["h"] // 2, min(18, c["h"])
        found = pic.mark(c["x"] - round(2.6 * tall), c["x"] + round(0.7 * tall), mid, ground)
        if found is not None and not _is_word(found, c["words"][0]):
            x, y, w, h, round_, on = found
            said = [v for v in c["words"] if v["x"] + v["w"] // 2 > x + w or v["w"] > 1.4 * w]
            text = _joined(said)["text"] if said else ""
            text = re.sub(r"^(?:[O0Q@o\u25cb\u25cf\u2022\u2610\u2611\u25a1]|\(\W?\))\s+(?=\S)", "", text) if said and said[0] is c["words"][0] else text
            text = {"yes": "Yes", "no": "No"}.get(text.lower(), text)
            if text:
                out.append({"role": "AXRadioButton" if round_ else "AXCheckBox", "title": text, "value": "1" if on else "0", "x": x, "y": y, "w": w, "h": h, "line": c, "seen": True, **layer})
                continue
        around = pic.box(max(left, c["x"] - 3), mid, ground)
        if around is not None and around[0] >= left - 4 and around[2] <= right + 4 and around[2] - around[0] < 0.97 * pic.width:
            boxes.setdefault(_near(around, boxes), {"in": [], "ground": ground})["in"].append(c)
        else:
            plain.append(c)
    for c in list(plain):  # an empty box under its name, or with the name in its upper line
        below = next((b for d in (14, 24) if (b := pic.box(c["x"] + 14, c["y"] + c["h"] + d, grounds[id(c)], 140)) is not None), None)
        if below is not None and below[3] - below[1] > 70 and any(o is not c and below[0] < o["x"] < below[2] and below[1] < o["y"] < below[3] for o in lines):
            continue  # a part of the page with a line around it
        if below is not None and -c["h"] <= below[1] - c["y"] - c["h"] < 26 and abs(below[0] - c["x"]) < 24:
            boxes.setdefault(_near(below, boxes), {"in": [], "ground": grounds[id(c)]})
    for (x0, y0, x1, y1), b in boxes.items():
        inside = sorted(b["in"], key=lambda c: (c["y"], c["x"]))
        if any(el.get("role") in ("AXButton", "AXLink", "AXTextField", "AXTextArea", "AXComboBox", "AXPopUpButton", "AXIncrementor") and _covers(el, {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}) and el["w"] * el["h"] < 4 * (x1 - x0) * (y1 - y0) for el in front or placed):  # not the shade over the whole page, which is a button
            plain += inside
            continue
        edge = [c for c in plain if abs(c["y"] + c["h"] / 2 - y0) <= 0.8 * c["h"] and x0 - 4 <= c["x"] < x1]  # its name stands in its upper line
        edge += [c for c in inside if c["y"] + c["h"] / 2 - y0 <= 0.4 * c["h"]]
        inside = [c for c in inside if c not in edge]
        over = max((c for c in plain if c not in edge and -2 <= y0 - c["y"] - c["h"] < 26 and x0 - 24 <= c["x"] < x1), key=lambda c: c["y"], default=None)
        said = " ".join(c["text"] for c in inside)
        if edge:
            name, value = named(edge[0]["text"]), said
        elif over is not None and not re.search(r"[*\u2731\uff0a]\W*$", said):
            name, value = named(over["text"]), said
        elif said and abs((inside[0]["x"] + inside[-1]["x"] + inside[-1]["w"]) / 2 - (x0 + x1) / 2) > 8 or re.search(r"[*\u2731\uff0a]\W*$", said):
            name, value = named(said), ""
        else:
            plain += inside  # words in the middle of a frame: a button
            continue
        value = _DIAL.sub("", value) if _DIAL.match(value) else value
        list_ = pic.arrow((x0, y0, x1, y1), b["ground"])
        value = ("Select" if list_ else "") if not value or _PLACEHOLDER.fullmatch(value) else value
        value = re.sub(r"\s+[vV\u2304\u25bc\u25be]$", "", value) if list_ else value
        if not edge and over is None:
            at = inside[0]
            out.append({"role": "AXStaticText", "value": name, "x": at["x"], "y": at["y"], "w": at["w"], "h": at["h"], "seen": True, **layer})
        elif edge:
            plain = [c for c in plain if c not in edge]
            out.append({"role": "AXStaticText", "value": name, "x": edge[0]["x"], "y": edge[0]["y"], "w": edge[0]["w"], "h": edge[0]["h"], "seen": True, **layer})
        out.append({"role": "AXPopUpButton" if list_ else "AXTextField", "title": name, "value": value, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "seen": True, **({"own_list": True} if list_ else {}), **layer})
    marks = [el for el in out if "line" in el]
    out += [{"role": "AXStaticText", "value": p["text"], "x": p["x"], "y": p["y"], "w": p["w"], "h": p["h"], "seen": True, **layer} for p in paragraphs(plain, [el["y"] for el in marks])]
    for el in marks:
        el.pop("line")
    return _in_order(out)


def _near(box: tuple, boxes: dict) -> tuple:
    return next((b for b in boxes if all(abs(p - q) <= 6 for p, q in zip(b, box, strict=True))), box)


def _covers(el: dict, c: dict) -> bool:
    x, y = c["x"] + c["w"] // 2, c["y"] + c["h"] // 2
    return el["x"] - 6 <= x <= el["x"] + el["w"] + 6 and el["y"] - 6 <= y <= el["y"] + el["h"] + 6


def _says(el: dict, text: str) -> bool:
    said, want = _plain(" ".join(str(el.get(k) or "") for k in ("title", "label", "value"))), _plain(text)
    return bool(want) and (want in said or len(want) > 12 and want[2:-2] in said)


def paragraphs(lines: list[dict], breaks: list[int] = ()) -> list[dict]:
    """The lines of one text, one under the other, as one: the question over "Yes" and "No" has six of them."""
    out: list[dict] = []
    for c in sorted(lines, key=lambda c: (c["y"], c["x"])):
        for p in reversed(out):
            gap = c["y"] - p["y"] - p["h"]
            if abs(c["x"] - p["x"]) <= 6 and -4 <= gap <= 0.75 * min(c["h"], p["last"]) and not re.search(r"[*\u2731\uff0a]\W*$", p["text"]) and not any(p["y"] + p["h"] <= b < c["y"] for b in breaks):
                p["text"] += " " + c["text"]
                p["w"], p["h"], p["last"] = max(p["w"], c["x"] + c["w"] - p["x"]), c["y"] + c["h"] - p["y"], c["h"]
                break
        else:
            out.append({**c, "last": c["h"]})
    return out


def _in_order(els: list[dict]) -> list[dict]:
    """Line by line, as accessibility tells them."""
    els = sorted(els, key=lambda el: el["y"] + (0 if el["role"] == "AXStaticText" else el["h"] // 2))
    out: list[dict] = []
    row: list[dict] = []
    for el in els:
        if row and abs((el["y"] + el["h"] // 2) - (row[0]["y"] + row[0]["h"] // 2)) > 8:
            out += sorted(row, key=lambda e: e["x"])
            row = []
        row.append(el)
    return out + sorted(row, key=lambda e: e["x"])
