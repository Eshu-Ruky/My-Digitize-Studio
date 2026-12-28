"""Convert a machine embroidery file to another format, stitch for stitch.

Nothing here touches the stitch engine: pyembroidery (MIT) reads the upload
and writes the target, so a conversion takes well under a second. The result
is then read back and compared with the upload, needle point by needle point,
and the comparison goes to the customer with the file.

What a conversion keeps and what it cannot:
* every needle point, in order, and every colour stop;
* every thread cut the upload has. A format that always cuts at a jump (PES)
  adds cuts; none is lost;
* thread colours only where the target can hold them. DST and EXP hold none;
  PES and JEF save the nearest colour on their own thread chart.
"""
from __future__ import annotations

import io
import math
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

# Formats whose reader was tested against real files (api/tests/test_stitch_convert.py).
READ_FORMATS = ("pes", "dst", "jef", "exp", "vp3", "xxx", "pec")
# The four machine files the converter sells.
WRITE_FORMATS = ("dst", "pes", "exp", "jef")
# The Design Studio's export also writes these (Viking/Pfaff and Singer); both keep true colours.
STUDIO_WRITE_FORMATS = WRITE_FORMATS + ("vp3", "xxx")
# Targets that cannot store thread colours, and targets that store the nearest chart colour.
NO_COLOR_FORMATS = ("dst", "exp")
CHART_COLOR_FORMATS = ("pes", "jef", "pec")

MAX_BYTES = 10 * 1024 * 1024
MAX_STITCHES = 200_000
# JEF has no trim command. The convention the stitch engine's JEF files follow
# (and the one this module writes) is three zero-length jumps for a trim. The
# library's defaults instead write no trims and, on reading, call every jump
# over 3 mm a trim, which invents a cut inside a long satin stitch.
READ_SETTINGS = {"jef": {"trims": True, "trim_at": 3, "trim_distance": None}}
WRITE_SETTINGS = {"jef": {"trims": True}}
# Needle points may move by one format unit (0.1 mm) when a format rounds.
POINT_TOLERANCE_MM = 0.15

# Thread colours for a file that stores none (DST, EXP): told apart easily, named on the page as samples.
SAMPLE_COLORS = ("#1B2A4A", "#C8102E", "#D4A853", "#2E7D5B", "#6C4AB6", "#E07A1F", "#3A8FB7", "#8A5A44")
FABRIC = (220, 211, 191)


class ConvertError(Exception):
    """A problem the customer can act on; the message is shown as is."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


@dataclass
class Design:
    """One stitch file, as the comparison and the drawing need it."""
    fmt: str
    points: list[tuple[float, float]]          # needle points in mm, in sewing order
    block_of: list[int]                        # colour block of each point
    cuts: set[int] = field(default_factory=set)       # i: the thread is cut after point i
    stops: set[int] = field(default_factory=set)      # i: a colour stop comes after point i
    moves: set[int] = field(default_factory=set)      # i: the needle jumps (sews nothing) after point i
    colors: list[str] | None = None            # one per block when the file stores colours
    trims: int = 0
    jumps: int = 0

    @property
    def blocks(self) -> int:
        return (self.block_of[-1] + 1) if self.block_of else 0

    @property
    def size_mm(self) -> tuple[float, float]:
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return (max(xs) - min(xs), max(ys) - min(ys))

    def block_stitches(self) -> list[int]:
        counts = [0] * self.blocks
        for b in self.block_of:
            counts[b] += 1
        return counts

    def summary(self) -> dict:
        w, h = self.size_mm
        return {"format": self.fmt, "stitches": len(self.points), "width_mm": round(w, 1),
                "height_mm": round(h, 1), "color_stops": self.blocks, "trims": self.trims,
                "colors": self.colors}


def file_format(filename: str) -> str:
    return Path(filename or "").suffix.lower().lstrip(".")


def _read(path: Path):
    import pyembroidery

    try:
        pattern = pyembroidery.read(str(path), READ_SETTINGS.get(file_format(path.name)))
    except Exception as exc:  # noqa: BLE001  a damaged or mislabelled file
        raise ConvertError(_unreadable(path)) from exc
    if pattern is None:
        raise ConvertError(_unreadable(path))
    return pattern


def _unreadable(path: Path) -> str:
    return (f"We couldn't read this as a .{path.suffix.lstrip('.').upper()} file. "
            "Please check that it opens in your embroidery software and try again.")


def design_from_pattern(pattern, fmt: str) -> Design:
    from pyembroidery import COLOR_CHANGE, COMMAND_MASK, END, JUMP, STITCH, STOP, TRIM

    d = Design(fmt=fmt, points=[], block_of=[])
    block = 0
    cut = stop = jumped = False
    for x, y, command in pattern.stitches:
        command &= COMMAND_MASK
        if command == STITCH:
            if d.points:
                last = len(d.points) - 1
                if stop:
                    d.stops.add(last)
                    block += 1
                if cut or stop:
                    d.cuts.add(last)
                if jumped:
                    d.moves.add(last)
            cut = stop = jumped = False
            d.points.append((x / 10.0, y / 10.0))
            d.block_of.append(block)
        elif command == TRIM:
            d.trims += 1
            cut = True
        elif command == JUMP:
            d.jumps += 1
            jumped = True
        elif command in (COLOR_CHANGE, STOP):
            stop = True
        elif command == END:
            break
    threads = [t.hex_color().upper() for t in pattern.threadlist]
    if d.blocks and len(threads) >= d.blocks:
        d.colors = threads[:d.blocks]
    return d


def read_design(path: Path) -> Design:
    design = design_from_pattern(_read(path), file_format(path.name))
    if not design.points:
        raise ConvertError("This file has no stitches in it.")
    return design


def compare(source: Design, result: Design) -> dict:
    """Is the converted file the same embroidery? Each answer is measured, not assumed."""
    same_count = len(source.points) == len(result.points)
    max_move = None
    if same_count:
        # formats place their origin differently: compare from each design's own corner
        sx = min(p[0] for p in source.points)
        sy = min(p[1] for p in source.points)
        rx = min(p[0] for p in result.points)
        ry = min(p[1] for p in result.points)
        max_move = max(math.hypot((a[0] - sx) - (b[0] - rx), (a[1] - sy) - (b[1] - ry))
                       for a, b in zip(source.points, result.points))
    sw, sh = source.size_mm
    rw, rh = result.size_mm
    out = {
        "same_stitches": same_count,
        "same_positions": bool(same_count and max_move is not None and max_move <= POINT_TOLERANCE_MM),
        "max_move_mm": None if max_move is None else round(max_move, 3),
        "same_size": abs(sw - rw) <= POINT_TOLERANCE_MM and abs(sh - rh) <= POINT_TOLERANCE_MM,
        "same_color_stops": source.stops == result.stops,
        "cuts_kept": source.cuts <= result.cuts,
        "cuts_added": len(result.cuts - source.cuts),
    }
    out["ok"] = all(out[k] for k in ("same_stitches", "same_positions", "same_size",
                                     "same_color_stops", "cuts_kept"))
    return out


def notes_for(source: Design, result: Design, target: str) -> list[str]:
    notes = []
    if source.colors is None:
        notes.append(f"Your .{source.fmt.upper()} file holds no thread colors, so the preview "
                     "uses sample colors. The color sheet lists the sewing order.")
    elif target in NO_COLOR_FORMATS:
        notes.append(f"A .{target.upper()} file cannot hold thread colors. "
                     "The color sheet lists the colors in sewing order.")
    elif target in CHART_COLOR_FORMATS and result.colors != source.colors:
        notes.append(f"A .{target.upper()} file uses its own thread chart, so each color is "
                     "saved as the nearest match on that chart.")
    return notes


def color_sheet(brand: str, source_name: str, out_name: str, source: Design, result: Design) -> str:
    w, h = result.size_mm
    colors = source.colors
    lines = [
        f"{brand} color sheet",
        "",
        f"File:        {out_name}",
        f"Made from:   {source_name}",
        f"Size:        {w:.1f} x {h:.1f} mm ({w / 25.4:.2f} x {h / 25.4:.2f} in)",
        f"Stitches:    {len(result.points):,}",
        f"Color stops: {result.blocks}",
        "",
    ]
    if colors is None:
        lines.append("The original file holds no thread colors. Thread the machine in the")
        lines.append("order your design calls for; the stops below are in sewing order.")
        lines.append("")
        lines.append("Stop   Stitches")
        lines += [f"{i + 1:<6} {n:,}" for i, n in enumerate(result.block_stitches())]
    else:
        lines.append("Colors are the ones stored in the original file, in sewing order.")
        lines.append("")
        lines.append("Stop   Color     Stitches")
        lines += [f"{i + 1:<6} {colors[i]:<9} {n:,}" for i, n in enumerate(result.block_stitches())]
    lines += ["", "Sew a test on scrap fabric before a production run."]
    return "\n".join(lines) + "\n"


def _shade(hex_color: str, factor: float) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(max(0, min(255, int(int(h[i:i + 2], 16) * factor))) for i in (0, 2, 4))


def draw_preview(design: Design, colors: list[str], max_px: int = 900, ppm: float | None = None) -> bytes:
    """A flat drawing of the thread, needle point to needle point, to scale.
    Not the engine's thread render: quick enough to need no waiting screen.
    Pass `ppm` (pixels per mm) to draw two designs to the same scale."""
    xs = [p[0] for p in design.points]
    ys = [p[1] for p in design.points]
    pad = 1.0
    x0, y0 = min(xs) - pad, min(ys) - pad
    w_mm, h_mm = max(xs) - x0 + pad, max(ys) - y0 + pad
    if ppm is None:
        ppm = max(2.0, min(12.0, max_px / max(w_mm, h_mm)))
    image = Image.new("RGB", (max(1, round(w_mm * ppm)), max(1, round(h_mm * ppm))), FABRIC)
    draw = ImageDraw.Draw(image)
    width = max(1, round(0.36 * ppm))
    run: list[tuple[float, float]] = []

    def flush(block: int) -> None:
        if len(run) > 1:
            color = colors[block % len(colors)]
            off = width * 0.3
            draw.line([(x + off, y + off) for x, y in run], fill=_shade(color, 0.62), width=width)
            draw.line(run, fill=_shade(color, 1.0), width=max(1, width - 1))
        run.clear()

    for i, (x, y) in enumerate(design.points):
        run.append(((x - x0) * ppm, (y - y0) * ppm))
        if i in design.cuts or i == len(design.points) - 1:
            flush(design.block_of[i])
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


@dataclass
class Conversion:
    data: bytes
    filename: str
    source: Design
    result: Design
    check: dict
    notes: list[str]
    preview_png: bytes
    preview_colors: list[str]
    sheet: str


def convert(data: bytes, filename: str, target: str, brand: str = "",
            targets: tuple[str, ...] = WRITE_FORMATS) -> Conversion:
    import pyembroidery

    source_fmt = file_format(filename)
    target = (target or "").lower().lstrip(".")
    if source_fmt not in READ_FORMATS:
        raise ConvertError("That isn't a stitch file we can open yet. Please use a "
                           + ", ".join(f.upper() for f in READ_FORMATS[:-1])
                           + f" or {READ_FORMATS[-1].upper()} file.", status=415)
    if target not in targets:
        raise ConvertError("Please choose " + ", ".join(f.upper() for f in targets[:-1])
                           + f" or {targets[-1].upper()}.", status=400)
    if len(data) > MAX_BYTES:
        raise ConvertError(f"That file is over {MAX_BYTES // (1024 * 1024)} MB. "
                           "Please use a smaller file.", status=413)
    stem = "".join(c if c.isalnum() or c in "-_ " else "_" for c in Path(filename).stem).strip()[:80] or "design"
    out_name = f"{stem}.{target}"

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"source.{source_fmt}"
        src.write_bytes(data)
        pattern = _read(src)
        source = design_from_pattern(pattern, source_fmt)
        if not source.points:
            raise ConvertError("This file has no stitches in it.")
        if len(source.points) > MAX_STITCHES:
            raise ConvertError(f"This design has {len(source.points):,} stitches. "
                               f"The converter takes up to {MAX_STITCHES:,}.", status=413)
        # A file with no colours gets the sample colours, in order, instead of
        # the random ones the writer would invent for PES and JEF.
        if source.colors is None:
            pattern.threadlist.clear()
            for i in range(source.blocks):
                pattern.add_thread({"hex": SAMPLE_COLORS[i % len(SAMPLE_COLORS)], "name": f"Stop {i + 1}"})
        out = Path(tmp) / f"result.{target}"
        try:
            pyembroidery.write(pattern, str(out), WRITE_SETTINGS.get(target))
        except Exception as exc:  # noqa: BLE001
            raise ConvertError("We couldn't write this design as a "
                               f".{target.upper()} file. Please try another format.") from exc
        out_bytes = out.read_bytes()
        result = read_design(out)

    check = compare(source, result)
    preview_colors = source.colors or [SAMPLE_COLORS[i % len(SAMPLE_COLORS)] for i in range(source.blocks)]
    return Conversion(
        data=out_bytes, filename=out_name, source=source, result=result, check=check,
        notes=notes_for(source, result, target),
        preview_png=draw_preview(result, preview_colors), preview_colors=preview_colors,
        sheet=color_sheet(brand or "Embroidery", Path(filename).name, out_name, source, result),
    )
