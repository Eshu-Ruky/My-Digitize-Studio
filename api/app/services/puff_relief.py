"""Make the raised parts of a 3D puff preview look raised.

The engine's realistic render is lit flat, so puff columns look the same as
flat satin. Given a mask of the puff parts (a second render of the same design
with puff elements in white and everything else in black, so both images share
one crop), this adds what the eye reads as height: a soft shadow cast down and
to the right on the fabric and flat stitching, a highlight along the top-left
edges, and shade along the bottom-right edges of each raised shape.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter


def mask_from_render(png_bytes: bytes, size: tuple[int, int]) -> Image.Image | None:
    """Puff mask (L, 0-255) from the white-on-black render, or None if it doesn't line up."""
    m = Image.open(io.BytesIO(png_bytes)).convert("L")
    if m.size != size:
        return None
    # Thread sheen makes the white puff thread render as streaky grey, and the
    # black flat thread catches a little light. Keep only clearly white pixels,
    # then close the gaps between stitch rows (dilate, then erode) so each
    # puff column becomes one solid shape. Pad with black first: the filters
    # copy the border outward, which would grow a shape that touches the crop
    # edge onto bare fabric.
    pad = 12
    solid = Image.new("L", (m.width + 2 * pad, m.height + 2 * pad), 0)
    solid.paste(m.point(lambda v: 255 if v > 110 else 0), (pad, pad))
    closed = solid.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    closed = closed.filter(ImageFilter.MinFilter(3))  # pull back off the outline
    closed = closed.crop((pad, pad, pad + m.width, pad + m.height))
    return closed.filter(ImageFilter.GaussianBlur(1.0))


HIGHLIGHT_CEILING = 0.94  # brightest a lit channel may get (240/255): pale and metallic thread keeps its colour


def add_puff_relief(image_png: bytes, mask: Image.Image, px_per_mm: float) -> bytes:
    img = Image.open(io.BytesIO(image_png)).convert("RGB")
    shift = max(3, int(round(0.9 * px_per_mm)))
    blur = shift * 0.6

    # The engine crops its render tight to the stitches, so a raised shape can
    # touch the right or bottom edge, and its shadow would be cut off there.
    # Pad every side (keeps the design centred) with the fabric colour by the
    # shadow's full reach: the offset plus three blur radii.
    pad = shift + int(np.ceil(3 * blur))
    fabric = img.getpixel((0, 0))
    padded = Image.new("RGB", (img.width + 2 * pad, img.height + 2 * pad), fabric)
    padded.paste(img, (pad, pad))
    mask_p = Image.new("L", padded.size, 0)
    mask_p.paste(mask, (pad, pad))

    a = np.asarray(padded).astype(np.float32) / 255.0
    m = np.asarray(mask_p).astype(np.float32) / 255.0  # 1 inside puff

    # Cast shadow: the mask moved down-right and blurred, only where it falls
    # outside the raised part.
    shadow_img = mask_p.transform(mask_p.size, Image.AFFINE, (1, 0, -shift, 0, 1, -shift), fillcolor=0)
    shadow = np.asarray(shadow_img.filter(ImageFilter.GaussianBlur(blur))).astype(np.float32) / 255.0
    shadow *= (1 - m)
    a *= (1 - 0.6 * shadow)[..., None]

    # Edge lighting inside the raised part, from the same top-left light.
    soft = np.asarray(mask_p.filter(ImageFilter.GaussianBlur(max(1.5, 0.5 * px_per_mm)))).astype(np.float32) / 255.0
    gy, gx = np.gradient(soft)
    # The mask rises from 0 to 1 going into the shape across its top and left
    # edges, so the gradient is positive there: those edges catch the light,
    # and the bottom and right edges (negative gradient) fall into shade.
    light = np.clip((gx + gy) * (4.0 * px_per_mm / 8), -1, 1) * m
    lit, shade = np.clip(light, 0, None), np.clip(light, None, 0)

    # Brighten by scaling the colour (keeps its hue) rather than mixing in
    # white, more for dark thread than pale, and never past the ceiling, so
    # white, silver and gold thread don't blow out.
    lum = a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    gain = 1 + (0.45 * lit + 0.08 * m) * (1 - lum)
    brightest = a.max(axis=-1)
    limit = np.maximum(HIGHLIGHT_CEILING, brightest) / np.maximum(brightest, 1e-3)
    a *= np.minimum(gain, limit)[..., None]
    a *= (1 + 0.6 * shade)[..., None]

    out = io.BytesIO()
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(out, format="PNG")
    return out.getvalue()
