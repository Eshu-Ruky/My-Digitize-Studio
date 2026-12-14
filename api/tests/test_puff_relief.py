import io

import numpy as np
from PIL import Image, ImageDraw

from app.services.puff_relief import add_puff_relief, mask_from_render


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _striped_mask(size=(200, 120)) -> Image.Image:
    """White puff block rendered as streaky thread rows on black, like the engine's render."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    for y in range(30, 90, 4):
        d.rectangle([60, y, 140, y + 2], fill=200)  # thread row, then a dark gap
    return m


def test_mask_closes_gaps_between_stitch_rows():
    mask = mask_from_render(_png(_striped_mask()), (200, 120))
    a = np.asarray(mask)
    assert a[50:70, 80:120].min() > 200  # solid inside
    assert a[5:15, 5:15].max() == 0  # nothing outside


def test_mask_refuses_mismatched_size():
    assert mask_from_render(_png(_striped_mask()), (100, 100)) is None


def test_relief_casts_shadow_and_lights_top_left_edge():
    base = Image.new("RGB", (200, 120), (240, 240, 240))
    ImageDraw.Draw(base).rectangle([60, 30, 140, 90], fill=(40, 60, 120))
    mask = mask_from_render(_png(_striped_mask()), (200, 120))
    out = np.asarray(Image.open(io.BytesIO(add_puff_relief(_png(base), mask, px_per_mm=7.87)))).astype(int)
    src = np.asarray(base).astype(int)
    assert out[97, 110].sum() < src[97, 110].sum() - 30  # shadow below-right on the fabric
    assert out[33, 100].sum() > src[33, 100].sum()  # top edge lit
    assert abs(out[5, 5].sum() - src[5, 5].sum()) < 3  # far fabric untouched


def test_light_and_shadow_agree_on_a_narrow_bar():
    # One light from the top left: the top/left edges of a raised 3 mm bar are
    # lighter than its bottom/right edges, and the cast shadow falls bottom right.
    flat = Image.new("RGB", (200, 120), (128, 128, 128))
    m = Image.new("L", (200, 120), 0)
    ImageDraw.Draw(m).rectangle([90, 20, 113, 100], fill=255)
    out = np.asarray(Image.open(io.BytesIO(add_puff_relief(_png(flat), m, px_per_mm=7.87))).convert("L")).astype(int)
    assert out[60, 92] > 140 > out[60, 111]      # left edge lit, right edge shaded
    assert out[22, 100] > out[98, 100]           # top edge lighter than bottom edge
    assert out[60, 116] < 100 and out[60, 86] >= 125  # shadow right of the bar, none on the left
