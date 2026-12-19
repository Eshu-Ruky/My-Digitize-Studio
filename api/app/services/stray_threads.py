"""The last check before a design goes out: no thread may join two objects.

Everything before this plans stitches by rule. This reads the finished
stitch file, which is exactly what the machine will sew, and asks of every
piece of thread: does it lie in stitching, or does it cross from one object
to another in plain sight? (Ruky, 2026-12-19: letters in a preview were
"held together by a piece of string", and no rule upstream had noticed.)

Think of the design in layers, as it is sewn: a backdrop, then a band, then
letters on the band. A piece of thread is fine when it lies

* in the solid stitching of its own colour block (a satin stitch across its
  column, a row of a fill, the travel hidden inside either), or
* under stitching that is sewn later and covers it, or
* along a line that is meant to be a line (a running-stitch outline; the
  caller passes those in).

Anywhere else it is a stray thread: it lies on bare fabric, or on top of an
earlier layer, where the eye sees it. `find` returns each one that shows for
more than `min_mm`. The needle walking between two letters and a jump the
machine was never told to trim both end up here; the difference is only
whether the needle went down on the way.

Solid stitching is found from the file itself: every stitch of a colour block
is drawn as a line the width of the thread, neighbouring lines are merged,
and whatever is still only one thread wide afterwards is not solid.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

PX_PER_MM = 10                 # the check's grain: 0.1 mm
THREAD_MM = 0.4                # a 40 wt thread lying flat
MERGE_MM = 0.5                 # stitches this close together read as one solid area
SOLID_MM = 0.7                 # anything narrower than this is a single thread, not an area
EDGE_MM = 0.1                  # a thread this close to solid stitching reads as part of it
SUSPECT_MM = 0.2               # first pass: anything showing this much is looked at again
MIN_MM = 0.5                   # a stray thread shorter than this can't be seen


@dataclass
class Stray:
    block: int                           # which colour block of the file, from 0
    start: tuple[float, float]           # mm, in the stitch file's own coordinates (y down)
    end: tuple[float, float]
    exposed_mm: float                    # the longest stretch of it in plain sight
    jump: bool                           # the needle was up (an untrimmed jump), not a stitch
    piece: int = 0                       # its place in the block

    def as_dict(self) -> dict:
        return {"block": self.block, "from_mm": [round(v, 2) for v in self.start],
                "to_mm": [round(v, 2) for v in self.end], "exposed_mm": round(self.exposed_mm, 2),
                "jump": self.jump}


def read_blocks(stitch_file: Path) -> list[list[tuple[tuple[float, float], tuple[float, float], bool]]]:
    """The file as colour blocks of thread pieces: (from, to, needle-was-up), in mm.

    A piece runs from one needle-down to the next. A trim or a colour change
    cuts the thread, so no piece spans one.
    """
    import pyembroidery as pe

    pattern = pe.read(str(stitch_file))
    if pattern is None:
        raise ValueError(f"unreadable stitch file: {stitch_file.name}")
    blocks: list[list] = [[]]
    last, cut, jumped = None, True, False
    for x, y, command in pattern.stitches:
        command &= 0xFF
        if command == pe.STITCH:
            point = (x / 10.0, y / 10.0)
            if last is not None and not cut:
                blocks[-1].append((last, point, jumped))
            last, cut, jumped = point, False, False
        elif command == pe.JUMP:
            jumped = True
        elif command == pe.TRIM:
            cut = True
        elif command in (pe.COLOR_CHANGE, pe.STOP, pe.END):
            cut = True
            if blocks[-1]:
                blocks.append([])
    blocks = [b for b in blocks if b]
    if not blocks:   # an empty read is a file the reader didn't understand, not a clean design
        raise ValueError(f"no stitches read from {stitch_file.name}")
    return blocks


def _px(value_mm: float) -> int:
    return max(1, round(value_mm * PX_PER_MM))


def _odd(pixels: int) -> int:
    return pixels | 1


def _solid(size: tuple[int, int], pieces, origin: tuple[float, float]) -> Image.Image:
    """Where a colour block's stitches lie side by side, as a mask."""
    lines = Image.new("L", size, 0)
    draw = ImageDraw.Draw(lines)
    for a, b, jumped in pieces:
        if not jumped:   # a jump is not stitching, whatever it passes over
            draw.line([((a[0] - origin[0]) * PX_PER_MM, (a[1] - origin[1]) * PX_PER_MM),
                       ((b[0] - origin[0]) * PX_PER_MM, (b[1] - origin[1]) * PX_PER_MM)],
                      fill=255, width=_px(THREAD_MM))
    merge, solid = _odd(_px(MERGE_MM)), _odd(_px(SOLID_MM))
    merged = lines.filter(ImageFilter.MaxFilter(merge)).filter(ImageFilter.MinFilter(merge))
    return merged.filter(ImageFilter.MinFilter(solid)).filter(ImageFilter.MaxFilter(solid))


def find(stitch_file: Path, lines_mm: list[list[tuple[float, float]]] | None = None,
         min_mm: float = MIN_MM) -> list[Stray]:
    """Every piece of thread in the file that shows for more than `min_mm` outside stitching.

    `lines_mm` are the lines that are meant to be lines (running-stitch
    elements), as point lists in the stitch file's coordinates.
    """
    blocks = read_blocks(stitch_file)
    points = [p for block in blocks for a, b, _ in block for p in (a, b)]
    if not points:
        return []
    margin = 2.0
    origin = (min(p[0] for p in points) - margin, min(p[1] for p in points) - margin)
    size = (_px(max(p[0] for p in points) - origin[0] + margin), _px(max(p[1] for p in points) - origin[1] + margin))

    meant = Image.new("L", size, 0)
    draw = ImageDraw.Draw(meant)
    for line in lines_mm or []:
        if len(line) >= 2:
            draw.line([((x - origin[0]) * PX_PER_MM, (y - origin[1]) * PX_PER_MM) for x, y in line],
                      fill=255, width=_px(THREAD_MM + 2 * MERGE_MM))

    # Twice over. A thread joining two letters is itself drawn into the first picture of
    # "solid stitching", where it bridges the gap it crosses and half hides itself. So the
    # first pass only collects suspects, and the second judges them against stitching
    # drawn without them.
    suspects: set[tuple[int, int]] = set()
    found: list[Stray] = []
    solid: list[Image.Image] = []
    for threshold in (SUSPECT_MM, min_mm):
        again = {index for index, _ in suspects}
        solid = [_solid(size, [piece for n, piece in enumerate(block) if (index, n) not in suspects], origin)
                 if (not suspects or index in again) else solid[index]
                 for index, block in enumerate(blocks)]
        found = _exposed(blocks, solid, meant, size, origin, threshold, only=suspects or None)
        suspects = {(stray.block, stray.piece) for stray in found}
        if not suspects:
            break
    found.sort(key=lambda s: (s.block, -s.exposed_mm))
    return found


def _exposed(blocks, solid, meant, size, origin, min_mm: float, only=None) -> list[Stray]:
    edge = _odd(2 * _px(EDGE_MM) + 1)
    found: list[Stray] = []
    later = Image.new("L", size, 0)            # stitching sewn after the block in hand: it covers
    for index in range(len(blocks) - 1, -1, -1):
        own = solid[index].filter(ImageFilter.MaxFilter(edge))
        hidden = np.asarray(ImageChops.lighter(ImageChops.lighter(own, later), meant)) > 0
        for n, (a, b, jumped) in enumerate(blocks[index]):
            if only is not None and (index, n) not in only:
                continue
            length = float(np.hypot(b[0] - a[0], b[1] - a[1]))
            if length < min_mm:
                continue
            steps = max(2, int(length * PX_PER_MM) + 1)
            xs = np.clip(np.rint((np.linspace(a[0], b[0], steps) - origin[0]) * PX_PER_MM).astype(int), 0, size[0] - 1)
            ys = np.clip(np.rint((np.linspace(a[1], b[1], steps) - origin[1]) * PX_PER_MM).astype(int), 0, size[1] - 1)
            shows = ~hidden[ys, xs]
            longest = run = 0
            for visible in shows:
                run = run + 1 if visible else 0
                longest = max(longest, run)
            exposed = longest * length / (steps - 1)
            if exposed >= min_mm:
                found.append(Stray(index, a, b, exposed, jumped, n))
        later = ImageChops.lighter(later, solid[index])
    return found
