"""The small picture for the model is made once for each screenshot, and is byte for byte what was made before."""

import random
from io import BytesIO

from PIL import Image, ImageDraw

from tantis.providers import openai_compatible as oc
from tantis.types import Frame


def _shot(seed: int, width: int = 1512, height: int = 982) -> Frame:
    r = random.Random(seed)
    im = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(im)
    for _ in range(200):
        draw.text((r.randrange(width - 60), r.randrange(height - 12)), "Open Save Search", fill=(r.randrange(200), 0, 0))
    out = BytesIO()
    im.save(out, "JPEG", quality=80)
    return Frame(out.getvalue(), width, height, 1.0, meta={})


def _as_before(frame: Frame, pixels: int) -> bytes:
    k = (pixels / (frame.width * frame.height)) ** 0.5
    with Image.open(BytesIO(frame.jpeg)) as im:
        small = im.convert("RGB").resize((int(im.width * k), int(im.height * k)), Image.Resampling.LANCZOS)
    out = BytesIO()
    small.save(out, "JPEG", quality=85)
    return out.getvalue()


def test_the_same_bytes_as_without_the_cache():
    oc._smaller.cache_clear()
    for seed, width, height in ((1, 1512, 982), (2, 1920, 1200), (3, 1568, 1018)):
        frame = _shot(seed, width, height)
        for pixels in (oc.LOOK_PIXELS, 800 * 600):
            for _ in range(2):
                small = oc.shrink(frame, pixels)
                assert small.jpeg == _as_before(frame, pixels)
                assert small.width * small.height <= pixels


def test_one_screenshot_is_encoded_once():
    oc._smaller.cache_clear()
    frame = _shot(4)
    first, second = oc.shrink(frame), oc.shrink(Frame(frame.jpeg, frame.width, frame.height, 2.0, meta={"seq": 2}))
    assert oc._smaller.cache_info().hits == 1 and first.jpeg == second.jpeg
    assert second.t == 2.0 and second.meta == {"seq": 2}  # the rest is the new frame's own


def test_a_broken_picture_is_passed_on():
    frame = Frame(b"not a picture", 4000, 3000, 1.0, meta={})
    assert oc.shrink(frame) is frame
