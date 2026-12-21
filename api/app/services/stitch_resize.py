"""Resize a machine embroidery file and keep its stitch density.

A stitch file is a list of needle points. Scaling the points changes the
density: at 150 % the same stitches cover more than twice the area and fabric
shows between the rows; at 60 % thread piles up. So the resizer has two ways
of working and says which one it used.

1. Re-stitched (50 % to 200 %). The stitch engine reads the file back into
   shapes (`document import-machine`: zigzag columns become satin columns,
   back-and-forth rows become fills, with the spacing, angle and underlay it
   measured from the stitches), scales the shapes (`document resize`) and sews
   them again at the density the file had. This is allowed only when the
   rebuilt design, sewn at the ORIGINAL size, matches the file: every colour's
   outline and thread length (`rebuild_gate`).
2. Scaled (90 % to 110 %). When the file cannot be rebuilt reliably, its own
   needle points are scaled. Within 10 % the density change is small, the
   range embroidery software makers advise for stitch-only files.

Either way the finished file is read back and its outline is compared with
the original's outline at the new size (`measure`); a file that fails is
never handed over.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .digitizer import CliError, CliRunner
from .stitch_convert import (MAX_BYTES, MAX_STITCHES, READ_FORMATS, SAMPLE_COLORS, WRITE_FORMATS,
                             WRITE_SETTINGS, ConvertError, Design, _read, color_sheet, compare,
                             draw_preview, file_format, notes_for, read_design)

MIN_SCALE, MAX_SCALE = 0.5, 2.0
# The range for a file that cannot be rebuilt: its own needle points, scaled.
PLAIN_MIN_SCALE, PLAIN_MAX_SCALE = 0.9, 1.1
# A request this close to 100 % is not a resize.
SAME_SIZE = 0.005
MIN_SIDE_MM, MAX_SIDE_MM = 8.0, 400.0

# --- When may a file be rebuilt? Measured at the original size. -------------
# Thread length of each colour, rebuilt over file. 10 % covers the engine's own
# travel and tie stitches; a wrong density or a doubled underlay reads 20 % up.
GATE_THREAD = 0.10
# Colours with less thread than this are judged by the whole design's thread
# only: on a short run a few tie stitches are a large share.
GATE_THREAD_MIN_MM = 400.0
# Share of each colour's sewn outline within 0.5 mm of the other's sewn area.
GATE_OUTLINE = 0.97

# --- Is the finished file the same design at the new size? ------------------
# The outline may sit this far from the original's scaled outline. Pull
# compensation and underlay are set again for the new widths, so the edge moves
# a little more on a bigger design.
FINAL_OUTLINE = 0.95
# Thread grows with the area for fills and satins (scale squared) and with the
# length for running stitch (scale): anything outside that band, with slack,
# is a design that was not sewn as it should be.
FINAL_THREAD_SLACK = 0.20

OUTLINE_REACH_MM = 0.5
THREAD_WIDTH_MM = 0.4

INKSTITCH_NS = "http://inkstitch.org/namespace"


class ResizeLimited(ConvertError):
    """The file cannot be rebuilt, and the size asked for is outside the range
    its own stitches can be scaled to. The customer can pick a size inside it."""

    def __init__(self, why: str, source: Design):
        w, h = source.size_mm
        super().__init__(
            "We couldn't rebuild every part of this file's stitches reliably, so we can only "
            f"change its size by up to {round((PLAIN_MAX_SCALE - 1) * 100)}% either way: "
            f"from {w * PLAIN_MIN_SCALE:.1f} to {w * PLAIN_MAX_SCALE:.1f} mm wide. "
            "Past that the stitches would sit too far apart or pile up.", status=422)
        self.why = why
        self.min_scale, self.max_scale = PLAIN_MIN_SCALE, PLAIN_MAX_SCALE


# ---------------------------------------------------------------------------
# Measuring one stitch file against another
# ---------------------------------------------------------------------------
def _center(d: Design) -> tuple[float, float]:
    xs = [p[0] for p in d.points]
    ys = [p[1] for p in d.points]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def sewn_runs(d: Design, scale: float = 1.0) -> list[list[list[tuple[float, float]]]]:
    """Per colour block, the stretches of thread that are actually sewn (a cut
    or a jump ends a stretch), around the design's centre, times `scale`."""
    cx, cy = _center(d)
    blocks: list[list[list[tuple[float, float]]]] = [[] for _ in range(d.blocks)]
    run: list[tuple[float, float]] = []
    for i, (x, y) in enumerate(d.points):
        run.append(((x - cx) * scale, (y - cy) * scale))
        last = i == len(d.points) - 1
        if last or i in d.cuts or i in d.moves or d.block_of[i + 1] != d.block_of[i]:
            if len(run) > 1:
                blocks[d.block_of[i]].append(run)
            run = []
    return blocks


def _thread_mm(runs: list[list[tuple[float, float]]]) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for run in runs for a, b in zip(run, run[1:]))


def thread_mm(d: Design) -> float:
    return sum(_thread_mm(runs) for runs in sewn_runs(d))


def _mask(runs, bounds, ppm: float, width_mm: float) -> Image.Image:
    x0, y0, x1, y1 = bounds
    image = Image.new("L", (int((x1 - x0) * ppm) + 3, int((y1 - y0) * ppm) + 3), 0)
    draw = ImageDraw.Draw(image)
    width = max(1, round(width_mm * ppm))
    for run in runs:
        draw.line([((x - x0) * ppm + 1, (y - y0) * ppm + 1) for x, y in run],
                  fill=255, width=width, joint="curve")
    return image


def _outline_within(a_runs, b_runs, bounds, ppm: float, a_width: float, b_width: float,
                    reach: float) -> float:
    """Share of the edge of A's sewn area that lies within `reach` mm of B's
    thread. A's area is its thread drawn `a_width` wide and closed, so rows a
    quarter millimetre apart read as one solid area with one edge."""
    if not a_runs:
        return 1.0
    if not b_runs:
        return 0.0
    k = 2 * max(1, round(0.2 * ppm)) + 1
    area = _mask(a_runs, bounds, ppm, a_width).filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))
    inner = area.filter(ImageFilter.MinFilter(3))
    near = _mask(b_runs, bounds, ppm, b_width + 2 * reach)
    import numpy as np

    edge = (np.asarray(area) > 0) & ~(np.asarray(inner) > 0)
    if not edge.any():
        return 1.0
    return float(((np.asarray(near) > 0) & edge).sum() / edge.sum())


def _best_shift(a_blocks, b_blocks) -> tuple[float, float]:
    """How far to move B so it lies on A. Both arrive centred on their own
    bounding box, and one stray stitch moves a bounding box: slide B up to
    1.6 mm each way and keep the position where the sewn areas overlap most.
    The thread is drawn 0.8 mm wide so a fill is one solid area: with thin
    lines the best overlap would be the one that lines up the rows."""
    import numpy as np

    pts = [p for blocks in (a_blocks, b_blocks) for runs in blocks for run in runs for p in run]
    reach, ppm = 8, 5.0   # 8 px at 5 px per mm
    bounds = (min(p[0] for p in pts) - 3, min(p[1] for p in pts) - 3,
              max(p[0] for p in pts) + 3, max(p[1] for p in pts) + 3)
    ppm = min(ppm, 1500 / max(bounds[2] - bounds[0], bounds[3] - bounds[1]))
    a = np.asarray(_mask([r for runs in a_blocks for r in runs], bounds, ppm, 0.8)) > 0
    b = np.asarray(_mask([r for runs in b_blocks for r in runs], bounds, ppm, 0.8)) > 0
    h, w = a.shape
    core = a[reach:h - reach, reach:w - reach]
    best, shift = -1, (0, 0)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            # B moved by (dx, dy): B's pixel (y - dy, x - dx) lands on (y, x)
            overlap = int((core & b[reach - dy:h - reach - dy, reach - dx:w - reach - dx]).sum())
            # on a tie, the smaller move
            if overlap > best or (overlap == best and abs(dx) + abs(dy) < abs(shift[0]) + abs(shift[1])):
                best, shift = overlap, (dx, dy)
    return shift[0] / ppm, shift[1] / ppm


def measure(source: Design, result: Design, scale: float = 1.0) -> dict:
    """`result` against `source` enlarged by `scale`, colour by colour.

    outline_within: share of the sewn outline within 0.5 mm of the other
    design's thread, the worse way round. An enlargement enlarges that 0.5 mm
    with the design (1 mm at 200 %), and the original's thread is drawn wider
    by the same factor so its enlarged rows still read as one area.
    thread_ratio: result's thread length over the source's own (unscaled) length.
    """
    a_blocks, b_blocks = sewn_runs(source, scale), sewn_runs(result)
    if not any(a_blocks) or not any(b_blocks):
        return {"blocks": [], "outline_within": 0.0, "thread_ratio": None,
                "same_colors": len(a_blocks) == len(b_blocks)}
    dx, dy = _best_shift(a_blocks, b_blocks)
    b_blocks = [[[(x + dx, y + dy) for x, y in run] for run in runs] for runs in b_blocks]
    pts = [p for blocks in (a_blocks, b_blocks) for runs in blocks for run in runs for p in run]
    bounds = (min(p[0] for p in pts) - 2, min(p[1] for p in pts) - 2,
              max(p[0] for p in pts) + 2, max(p[1] for p in pts) + 2)
    ppm = max(4.0, min(10.0, 2500 / max(bounds[2] - bounds[0], bounds[3] - bounds[1])))
    source_runs = sewn_runs(source)
    grow = max(1.0, scale)
    a_width, b_width, reach = THREAD_WIDTH_MM * grow, THREAD_WIDTH_MM, OUTLINE_REACH_MM * grow
    rows = []
    for i in range(max(len(a_blocks), len(b_blocks))):
        a = a_blocks[i] if i < len(a_blocks) else []
        b = b_blocks[i] if i < len(b_blocks) else []
        within = min(_outline_within(a, b, bounds, ppm, a_width, b_width, reach),
                     _outline_within(b, a, bounds, ppm, b_width, a_width, reach))
        ta = _thread_mm(source_runs[i]) if i < len(source_runs) else 0.0
        tb = _thread_mm(b)
        rows.append({"block": i + 1, "outline_within": round(within, 4),
                     "thread_mm": round(ta, 1), "thread_ratio": round(tb / ta, 3) if ta else None})
    total_a = sum(_thread_mm(r) for r in source_runs)
    total_b = sum(_thread_mm(r) for r in b_blocks)
    return {"blocks": rows,
            "outline_within": min(r["outline_within"] for r in rows),
            "thread_ratio": round(total_b / total_a, 3) if total_a else None,
            "same_colors": len(a_blocks) == len(b_blocks),
            "moved_mm": [round(dx, 2), round(dy, 2)]}


def rebuild_gate(at_size: dict) -> tuple[bool, str]:
    """May this file be re-stitched? `at_size` is `measure` of the rebuilt
    design sewn at the original size, against the file."""
    if not at_size["same_colors"]:
        return False, "the number of color stops changed"
    overall = at_size["thread_ratio"]
    if overall is None or abs(overall - 1) > GATE_THREAD:
        return False, f"thread length {overall} of the file's"
    for b in at_size["blocks"]:
        if b["outline_within"] < GATE_OUTLINE:
            return False, f"color {b['block']}: outline match {b['outline_within']}"
        ratio = b["thread_ratio"]
        if b["thread_mm"] >= GATE_THREAD_MIN_MM and (ratio is None or abs(ratio - 1) > GATE_THREAD):
            return False, f"color {b['block']}: thread length {ratio} of the file's"
    return True, ""


def final_gate(check: dict, scale: float) -> tuple[bool, str]:
    """Is the finished file the original design at the new size?"""
    if not check["same_colors"]:
        return False, "the number of color stops changed"
    if check["outline_within"] < FINAL_OUTLINE:
        return False, f"outline match {check['outline_within']}"
    ratio = check["thread_ratio"]
    low, high = sorted((scale, scale * scale))
    if ratio is None or not low * (1 - FINAL_THREAD_SLACK) <= ratio <= high * (1 + FINAL_THREAD_SLACK):
        return False, f"thread length {ratio} of the file's at scale {scale}"
    return True, ""


# ---------------------------------------------------------------------------
# The rebuilt design's settings
# ---------------------------------------------------------------------------
_ATTR = re.compile(r'(inkstitch:fill_underlay_angle=")([^"]*)(")')


def single_underlay_angles(svg_path: Path) -> int:
    """`import-machine` writes one underlay angle per stretch of underlay it
    found. A fill sewn in several sections (around another shape) has several
    stretches at the same angle, and "90 90" then sews the whole underlay
    twice. Keep each angle once; a real cross-hatch ("45 -45") stays.
    Returns how many fills were corrected."""
    changed = 0

    def once(match: re.Match) -> str:
        nonlocal changed
        angles = match.group(2).split()
        kept = list(dict.fromkeys(angles))
        if len(kept) != len(angles):
            changed += 1
        return match.group(1) + " ".join(kept) + match.group(3)

    text = svg_path.read_text(encoding="utf-8")
    fixed = _ATTR.sub(once, text)
    if changed:
        svg_path.write_text(fixed, encoding="utf-8")
    return changed


def _median(values: list[float]) -> float | None:
    values = sorted(values)
    return values[len(values) // 2] if values else None


def spacing_of(svg_path: Path) -> dict:
    """The density settings the design is sewn with: the middle value of the
    fills' row spacing and of the satins' zigzag spacing, in mm."""
    text = svg_path.read_text(encoding="utf-8")
    rows = [float(v) for v in re.findall(r'inkstitch:row_spacing_mm="([0-9.]+)"', text)]
    zigzag = [float(v) for v in re.findall(r'inkstitch:zigzag_spacing_mm="([0-9.]+)"', text)]
    return {"fill_row_mm": _median(rows), "satin_mm": _median(zigzag)}


# ---------------------------------------------------------------------------
# The two ways of resizing
# ---------------------------------------------------------------------------
@dataclass
class Resized:
    data: bytes
    filename: str
    method: str                 # "restitched" | "scaled"
    scale: float
    source: Design
    result: Design
    check: dict                 # the finished file against the original at the new size
    found: list[dict]           # what the engine recognised, colour by colour
    spacing: dict               # density settings before and after (re-stitched only)
    notes: list[str]
    before_png: bytes
    after_png: bytes
    preview_colors: list[str]
    sheet: str
    why_scaled: str = ""        # staff detail when a rebuild was not allowed
    steps: list[dict] = field(default_factory=list)


def _checked_inputs(data: bytes, filename: str, target: str, scale: float) -> tuple[str, str]:
    source_fmt = file_format(filename)
    target = (target or "").lower().lstrip(".")
    if source_fmt not in READ_FORMATS:
        raise ConvertError("That isn't a stitch file we can open yet. Please use a "
                           + ", ".join(f.upper() for f in READ_FORMATS[:-1])
                           + f" or {READ_FORMATS[-1].upper()} file.", status=415)
    if target not in WRITE_FORMATS:
        raise ConvertError("Please choose DST, PES, EXP or JEF.", status=400)
    if len(data) > MAX_BYTES:
        raise ConvertError(f"That file is over {MAX_BYTES // (1024 * 1024)} MB. "
                           "Please use a smaller file.", status=413)
    if not isinstance(scale, (int, float)) or not math.isfinite(scale) \
            or not MIN_SCALE - 1e-9 <= scale <= MAX_SCALE + 1e-9:
        raise ConvertError(f"Please choose a size between {round(MIN_SCALE * 100)}% and "
                           f"{round(MAX_SCALE * 100)}% of the original.", status=400)
    if abs(scale - 1) < SAME_SIZE:
        raise ConvertError("That is the size the file already has. Please choose a new size.", status=400)
    return source_fmt, target


def inspect(data: bytes, filename: str) -> tuple[Design, list[str], bytes]:
    """What the page shows as soon as a file is chosen: its figures and a
    drawing of its stitches. No engine. Returns (design, colours, PNG)."""
    import tempfile

    source_fmt = file_format(filename)
    if source_fmt not in READ_FORMATS:
        raise ConvertError("That isn't a stitch file we can open yet. Please use a "
                           + ", ".join(f.upper() for f in READ_FORMATS[:-1])
                           + f" or {READ_FORMATS[-1].upper()} file.", status=415)
    if len(data) > MAX_BYTES:
        raise ConvertError(f"That file is over {MAX_BYTES // (1024 * 1024)} MB. "
                           "Please use a smaller file.", status=413)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"source.{source_fmt}"
        path.write_bytes(data)
        source = read_design(path)
    if len(source.points) > MAX_STITCHES:
        raise ConvertError(f"This design has {len(source.points):,} stitches. "
                           f"The resizer takes up to {MAX_STITCHES:,}.", status=413)
    colors = source.colors or [SAMPLE_COLORS[i % len(SAMPLE_COLORS)] for i in range(source.blocks)]
    return source, colors, draw_preview(source, colors)


def read_source(data: bytes, filename: str, target: str, scale: float, folder: Path) -> tuple[Path, Design]:
    """Check the request and the upload, and leave the upload in `folder`.
    Quick (no engine): the upload route answers with this before the job runs."""
    source_fmt, _ = _checked_inputs(data, filename, target, scale)
    path = folder / f"source.{source_fmt}"
    path.write_bytes(data)
    source = read_design(path)
    if len(source.points) > MAX_STITCHES:
        raise ConvertError(f"This design has {len(source.points):,} stitches. "
                           f"The resizer takes up to {MAX_STITCHES:,}.", status=413)
    w, h = source.size_mm
    if max(w, h) * scale > MAX_SIDE_MM:
        raise ConvertError(f"At that size the design would be {w * scale:.0f} x {h * scale:.0f} mm. "
                           f"The resizer goes up to {MAX_SIDE_MM:.0f} mm on the longer side.", status=400)
    if max(w, h) * scale < MIN_SIDE_MM:
        raise ConvertError(f"At that size the design would be {w * scale:.1f} x {h * scale:.1f} mm, "
                           "too small to sew.", status=400)
    return path, source


def safe_stem(filename: str) -> str:
    return "".join(c if c.isalnum() or c in "-_ " else "_" for c in Path(filename).stem).strip()[:80] or "design"


def _plain_scaled(source_path: Path, source: Design, out: Path, target: str, scale: float) -> None:
    import pyembroidery

    pattern = _read(source_path)
    for stitch in pattern.stitches:
        stitch[0] *= scale
        stitch[1] *= scale
    if source.colors is None:
        pattern.threadlist.clear()
        for i in range(source.blocks):
            pattern.add_thread({"hex": SAMPLE_COLORS[i % len(SAMPLE_COLORS)], "name": f"Stop {i + 1}"})
    try:
        pyembroidery.write(pattern, str(out), WRITE_SETTINGS.get(target))
    except Exception as exc:  # noqa: BLE001
        raise ConvertError(f"We couldn't write this design as a .{target.upper()} file. "
                           "Please try another format.") from exc


def _found(payload: dict) -> list[dict]:
    rows = []
    for block in payload.get("blocks", []):
        e = block.get("elements", {})
        rows.append({"block": block.get("block"), "color": block.get("color"),
                     "satin": e.get("satin", 0), "fill": e.get("fill", 0),
                     "running": e.get("running", 0), "manual": e.get("manual", 0)})
    return rows


def cut_carried_jumps(source_path: Path, out: Path) -> int:
    """Write a copy of the file with a thread cut at every jump of 2 mm or more
    that has none. A jump without a cut drags the thread across the fabric; the
    engine's importer rebuilds that dragged thread as a line of running stitch,
    which cannot be snipped off afterwards. With the cut the rebuilt design
    jumps and trims there instead. Returns the number of cuts added (0: no copy
    was written, or the copy did not read back as the same stitches)."""
    import pyembroidery
    from pyembroidery import COMMAND_MASK, JUMP, STITCH, TRIM

    pattern = _read(source_path)
    stitches = pattern.stitches
    copy = pyembroidery.EmbPattern()
    copy.threadlist = list(pattern.threadlist)
    added, i = 0, 0
    while i < len(stitches):
        if stitches[i][2] & COMMAND_MASK != JUMP:
            copy.stitches.append(list(stitches[i]))
            i += 1
            continue
        j = i
        while j < len(stitches) and stitches[j][2] & COMMAND_MASK == JUMP:
            j += 1
        before = stitches[i - 1] if i else None
        if before is not None and before[2] & COMMAND_MASK == STITCH \
                and j < len(stitches) and stitches[j][2] & COMMAND_MASK == STITCH \
                and math.hypot(stitches[j][0] - before[0], stitches[j][1] - before[1]) >= 20:  # 1/10 mm
            copy.stitches.append([before[0], before[1], TRIM])
            added += 1
        copy.stitches.extend(list(st) for st in stitches[i:j])
        i = j
    if not added:
        return 0
    fmt = file_format(source_path.name)
    try:
        pyembroidery.write(copy, str(out), WRITE_SETTINGS.get(fmt))
        same = compare(read_design(source_path), read_design(out))
    except Exception:  # noqa: BLE001  a format the library cannot write back: use the upload as it is
        return 0
    if not (same["same_stitches"] and same["same_positions"] and same["same_color_stops"] and same["cuts_kept"]):
        out.unlink(missing_ok=True)
        return 0
    return added


def _restitch(cli: CliRunner, work: Path, source_path: Path, source: Design, target: str,
              scale: float) -> tuple[Path | None, list[dict], dict, str]:
    """Try the engine. Returns (file or None, what was found, spacing, why not)."""
    project = work / "design.inkstitch-cli.json"
    svg = work / "design.svg"
    engine_input = work / f"engine-input.{source.fmt}"
    if not cut_carried_jumps(source_path, engine_input):
        engine_input = source_path
    try:
        # --no-check: the engine's own comparison is with the file it is handed;
        # ours below is with the customer's upload, on the file actually written
        payload = cli.run("import", ["document", "import-machine", "--project", str(project),
                                     "--file", str(engine_input), "--svg-out", str(svg),
                                     "--no-check", "--force"])
    except CliError as exc:
        return None, [], {}, f"import-machine: {exc.detail}"
    found = _found(payload)
    manual = sum(row["manual"] for row in found)
    if manual:
        # stitches the engine could not name stay needle points, and needle
        # points do not keep their density when scaled
        return None, found, {}, f"{manual} run(s) of stitches were not recognised"

    try:
        if single_underlay_angles(svg):
            # the SVG changed outside the engine's project: open it as a new one
            project = work / "corrected.inkstitch-cli.json"
            cli.run("open", ["document", "open", "--project", str(project), "--svg", str(svg)])
        # sew the rebuilt design at the original size and measure it against the upload
        same_size = work / f"same-size.{source.fmt if source.fmt in WRITE_FORMATS else 'pes'}"
        cli.run("export same size", ["export", "file", "--project", str(project),
                                     "--format", same_size.suffix[1:], "--out", str(same_size),
                                     "--overlay", "--no-engine-check"])
        ok, why = rebuild_gate(measure(source, read_design(same_size)))
        if not ok:
            return None, found, {}, why

        before = spacing_of(svg)
        cli.run("resize", ["document", "resize", "--project", str(project), "--scale", f"{scale:.6f}"])
        out = work / f"result.{target}"
        cli.run("export", ["export", "file", "--project", str(project), "--format", target,
                           "--out", str(out), "--overlay", "--no-engine-check"])
        after = spacing_of(svg)
    except (CliError, ConvertError) as exc:
        return None, found, {}, f"engine: {getattr(exc, 'detail', '') or exc}"
    return out, found, {"before": before, "after": after}, ""


def resize(data: bytes, filename: str, target: str, scale: float, *, work: Path, cli: CliRunner,
           brand: str = "") -> Resized:
    """Resize `data` to `scale` times its size as a `target` file. `work` is an
    empty folder for this one job. Raises ConvertError (ResizeLimited when a
    smaller change would work)."""
    target = (target or "").lower().lstrip(".")
    source_path, source = read_source(data, filename, target, scale, work)
    out_name = f"{safe_stem(filename)}-{round(scale * 100)}pct.{target}"

    out, found, spacing, why_not = _restitch(cli, work, source_path, source, target, scale)
    method, result, check = "restitched", None, {}
    if out is not None:
        result = read_design(out)
        check = measure(source, result, scale)
        ok, why = final_gate(check, scale)
        if not ok:
            out, why_not = None, f"finished file: {why}"
    if out is None:
        method = "scaled"
        if not PLAIN_MIN_SCALE - 1e-9 <= scale <= PLAIN_MAX_SCALE + 1e-9:
            raise ResizeLimited(why_not, source)
        out = work / f"scaled.{target}"
        _plain_scaled(source_path, source, out, target, scale)
        result = read_design(out)
        check = measure(source, result, scale)
        if not check["same_colors"] or check["outline_within"] < 0.99:
            raise ConvertError("We resized this file, but the result did not match the original "
                               "design, so we stopped. Please try another format.")
        spacing = {}

    check["ok"] = True
    # a file with no colours is drawn in the ones the resized file carries, else in sample colours
    colors = source.colors or result.colors or [SAMPLE_COLORS[i % len(SAMPLE_COLORS)]
                                                for i in range(source.blocks)]
    sw, sh = source.size_mm
    rw, rh = result.size_mm
    ppm = max(2.0, min(12.0, 900 / (max(sw, sh, rw, rh) + 2)))
    notes = notes_for(source, result, target)
    if method == "scaled":
        notes.insert(0, "We couldn't rebuild every part of this file reliably, so its own stitches were "
                        f"scaled. The stitch count is unchanged and the rows sit {abs(scale - 1) * 100:.0f}% "
                        f"{'further apart' if scale > 1 else 'closer together'}.")
    return Resized(
        data=out.read_bytes(), filename=out_name, method=method, scale=scale, source=source,
        result=result, check=check, found=found, spacing=spacing, notes=notes,
        before_png=draw_preview(source, colors, ppm=ppm), after_png=draw_preview(result, colors, ppm=ppm),
        preview_colors=colors,
        sheet=color_sheet(brand or "Embroidery", Path(filename).name, out_name, source, result),
        why_scaled=why_not, steps=list(cli.log),
    )
