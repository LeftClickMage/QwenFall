"""Blender's two bars of icons without names: the toolbar of the 3D viewport and the column of the properties editor.

Each is found by its own shape in the picture, not by a place in pixels: the toolbar is a stack of dark cells in groups
of 2, 4, 2 and 1, and the column is small icons in groups of 1, 5, 1 and 7. Only a picture that has exactly that shape
says which icon is which; in another mode, another theme or with another object selected there is another shape, and then
nothing is said (28 December 2026)."""

from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageChops, ImageFilter

from .point_places import BLENDER_TABS, BLENDER_TABS_TEXTURE, BLENDER_TOOLS


def _runs(flags: list[bool], join: int = 0, least: int = 1) -> list[tuple[int, int]]:
    """(start, end) of the stretches that are True, those that are `join` or less apart taken as one."""
    out: list[list[int]] = []
    for i, on in enumerate(flags):
        if not on:
            continue
        if out and i - out[-1][1] - 1 <= join:
            out[-1][1] = i
        else:
            out.append([i, i])
    return [(a, b) for a, b in out if b - a + 1 >= least]


def toolbar(rgb: Image.Image) -> list[list[tuple[int, int, int, int]]] | None:
    """The cells of the toolbar, group by group, in the picture's pixels."""
    w, h = rgb.size
    px = rgb.load()

    def cell(x, y):
        r, g, b = px[x, y][:3]
        return max(r, g, b) < 52 or b > r + 28 and b > 120 and g > 80  # dark, or the blue of the chosen tool

    for x in range(3, w // 2, 2):
        runs = _runs([cell(x, y) for y in range(h)], join=4, least=14)
        for i in range(len(runs) - 3):
            four = runs[i : i + 4]
            tall = [b - a + 1 for a, b in four]
            one = tall[3]
            if not (18 <= one <= 70 and 1.8 <= tall[0] / one <= 2.4 and 3.6 <= tall[1] / one <= 4.8 and 1.8 <= tall[2] / one <= 2.4):
                continue
            if any(not 2 <= four[k + 1][0] - four[k][1] <= one // 2 for k in range(3)):
                continue
            # how wide the cells are, from the middle of the last one's upper edge
            y = four[3][0] + 2
            left = right = x
            while left > 0 and cell(left - 1, y):
                left -= 1
            while right < w - 1 and cell(right + 1, y):
                right += 1
            if not 0.8 * one <= right - left + 1 <= 1.6 * one:
                continue
            groups = []
            for (top, foot), names in zip(four, BLENDER_TOOLS):
                each = (foot - top + 1) / len(names)
                groups.append([(left, round(top + k * each), right - left + 1, round(each)) for k in range(len(names))])
            return groups
    return None


def tab_column(rgb: Image.Image) -> list[list[tuple[int, int, int, int]]] | None:
    """The icons of the properties editor, group by group (1, 5, 1, then 7 or 8), in the picture's pixels."""
    w, h = rgb.size
    grey = rgb.convert("L")
    edges = ImageChops.difference(grey, grey.filter(ImageFilter.BoxBlur(6)))
    px = edges.load()
    for x in range(int(0.6 * w), w - 20, 3):
        flags = [sum(px[x + d, y] > 22 for d in range(0, 16, 2)) >= 2 for y in range(h)]
        blobs = [(a, b) for a, b in _runs(flags, join=2, least=7) if b - a + 1 <= 26]
        centers = [(a + b) / 2 for a, b in blobs]
        for i in range(len(centers) - 13):
            pitch = centers[i + 3] - centers[i + 2]
            if not 18 <= pitch <= 44:
                continue
            groups, one = [], [i]
            for j in range(i + 1, min(len(centers), i + 16)):
                gap = centers[j] - centers[j - 1]
                if gap < 0.8 * pitch or gap > 1.8 * pitch:
                    break
                if gap > 1.14 * pitch:
                    groups.append(one)
                    one = [j]
                else:
                    one.append(j)
            groups.append(one)
            sizes = [len(g) for g in groups]
            if sizes[:3] == [1, 5, 1] and len(sizes) >= 4 and sizes[3] in (7, 8):
                side = round(0.8 * pitch)
                return [[(x + 8 - side // 2, round(centers[j] - side / 2), side, side) for j in g] for g in groups[:4]]
    return None


def blender(look, name: str, noun: str) -> tuple[tuple[int, int, int, int], str, str] | None:
    """(the rectangle in global points, what it is called, where it is) of one of Blender's icons, or None."""
    if not look.picture or len(look.picture_rect) != 4:
        return None
    tools = {n for g in BLENDER_TOOLS for n in g}
    tabs = {n for g in BLENDER_TABS_TEXTURE for n in g}
    if name not in tools and name not in tabs:
        return None
    with Image.open(BytesIO(look.picture)) as im:
        rgb = im.convert("RGB")
    k = rgb.width / look.picture_rect[2]

    def place(box):
        x, y, w, h = box
        return (round(look.picture_rect[0] + x / k), round(look.picture_rect[1] + y / k), round(w / k), round(h / k))

    if name in tools and noun in ("", "tool", "button", "icon") and (groups := toolbar(rgb)):
        for boxes, names in zip(groups, BLENDER_TOOLS):
            if name in names:
                return place(boxes[names.index(name)]), name.title(), "tool in the toolbar on the left of the 3D view"
    if name in tabs and noun in ("", "button", "icon", "property", "setting", "panel", "tab") and (groups := tab_column(rgb)):
        for boxes, names in zip(groups, BLENDER_TABS if len(groups[3]) == 7 else BLENDER_TABS_TEXTURE):
            if name in names:
                return place(boxes[names.index(name)]), f"{name.title()} properties" if name != "tool" else "Tool settings", "icon in the column beside the properties"
    return None
