import io

import numpy as np
from PIL import Image, ImageDraw

from app.services.puff_relief import add_puff_relief, mask_from_render


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _relief(base: Image.Image, mask: Image.Image) -> np.ndarray:
    """Relief output cropped back to the input's frame (the output is padded on every side)."""
    out = Image.open(io.BytesIO(add_puff_relief(_png(base), mask, px_per_mm=7.87)))
    pad = (out.width - base.width) // 2
    assert pad > 0 and out.height - base.height == 2 * pad
    return np.asarray(out.crop((pad, pad, pad + base.width, pad + base.height))).astype(int)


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
    out = _relief(base, mask)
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
    out = _relief(flat, m).mean(axis=-1)
    assert out[60, 92] > 140 > out[60, 111]      # left edge lit, right edge shaded
    assert out[22, 100] > out[98, 100]           # top edge lighter than bottom edge
    assert out[60, 116] < 100 and out[60, 86] >= 125  # shadow right of the bar, none on the left


def test_shadow_is_not_cut_off_when_the_shape_touches_the_crop_edge():
    # The engine crops tight, so a raised shape can touch the bottom-right corner.
    base = Image.new("RGB", (120, 80), (240, 240, 240))
    m = Image.new("L", (120, 80), 0)
    ImageDraw.Draw(m).rectangle([60, 40, 119, 79], fill=255)
    out = np.asarray(Image.open(io.BytesIO(add_puff_relief(_png(base), m, px_per_mm=7.87)))).astype(int)
    pad = (out.shape[1] - 120) // 2
    below_right = out[pad + 80 + 4, pad + 100]  # fabric just past the old bottom edge
    assert below_right.sum() < 240 * 3 - 60  # the shadow continues there
    assert (out[-1, -1] == out[0, 0]).all()  # and has faded out before the new edge


def test_pale_and_metallic_thread_keep_their_colour_under_the_highlight():
    for colour in [(245, 245, 242), (190, 192, 198), (212, 175, 55)]:  # white, silver, gold
        base = Image.new("RGB", (200, 120), (30, 30, 30))
        ImageDraw.Draw(base).rectangle([60, 30, 140, 90], fill=colour)
        m = Image.new("L", (200, 120), 0)
        ImageDraw.Draw(m).rectangle([60, 30, 140, 90], fill=255)
        out = _relief(base, m)
        lit = out[30:90, 60:140]
        assert lit.max() <= max(240, max(colour)), colour  # never blown out to white
        top_left = out[33, 100]
        ratio_in = np.array(colour) / max(colour)
        ratio_out = top_left / top_left.max()
        assert np.abs(ratio_in - ratio_out).max() < 0.03, (colour, top_left)  # same hue


def test_mask_does_not_spill_onto_fabric_at_the_crop_edge():
    # Thread rows stop 2 px above the bottom of a tight crop; the mask must too.
    m = Image.new("L", (200, 120), 0)
    d = ImageDraw.Draw(m)
    for y in range(60, 118, 4):
        d.rectangle([60, y, 140, y + 2], fill=200)
    mask = np.asarray(mask_from_render(_png(m), (200, 120)))
    assert mask[90, 100] > 200
    assert mask[119, 100] < 40
