"""Measure each built-in font's stem ratio (H stem width / cap height).

Run after adding a font, then copy the number into catalog.json:

    python fonts/measure_stems.py

Variable fonts are measured at their default instance, which is the one the
browser preview (opentype.js) and `tools text-to-satin` use when no weight is
given.
"""
import glob
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PUFF_MIN_MM, PUFF_MAX_MM = 3.0, 7.0


def stem_ratio(path: str) -> float:
    font = ImageFont.truetype(path, 400)
    im = Image.new("L", (800, 800), 0)
    ImageDraw.Draw(im).text((100, 50), "H", font=font, fill=255)
    left, top, right, bottom = im.getbbox()
    cap = bottom - top
    y = (top + bottom) // 2 - cap // 4  # above the crossbar
    row = [im.getpixel((x, y)) > 128 for x in range(im.width)]
    start = row.index(True)
    end = start
    while row[end]:
        end += 1
    return (end - start) / cap


if __name__ == "__main__":
    for f in sorted(glob.glob(os.path.join(HERE, "files", "*.ttf"))):
        r = stem_ratio(f)
        print(f"{os.path.basename(f):32s} stem_ratio={r:.3f}  "
              f"puff cap height {PUFF_MIN_MM / r:.1f}-{PUFF_MAX_MM / r:.1f} mm")
