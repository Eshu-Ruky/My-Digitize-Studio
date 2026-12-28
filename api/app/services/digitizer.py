"""The only module that talks to cli-anything-inkstitch.

Routers call `run_digitize_job(job_id)`; everything below is private to this
boundary (see ARCHITECTURE.md, "The CLI adapter boundary"). Each CLI call goes
through `CliRunner.run`, so a step can later be swapped for another binary or
service that reads and writes the same files in the job workspace.

CLI facts used here come from the CLI repository:
* skills/cli-anything-inkstitch/SKILL.md (workflow, "Rules for agents": `--json`
  goes before the command, exit codes 1/2/3/4, absolute paths);
* skills/3d-puff/SKILL.md (sequence before puff, never after; 3-7 mm columns);
* skills/cli-anything-inkstitch/references/commands.md (flags and payloads).
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
import time
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from ..catalog import FontCatalog, font_catalog, pricing_table
from ..config import Settings, get_settings
from ..pricing import quote
from ..store import PREVIEWS_BUCKET, STITCH_BUCKET, Store, get_store, now_iso
from . import ai_vectorizer, redraw_svg, stitch_decisions, stitch_fonts, svg_colors
from .lettering_check import check_lettering
from .light_thread import (MARKERS, is_light, marker_mask, restore_light_threads,
                           true_stop_colors)
from .puff_relief import add_puff_relief, mask_from_render
from . import stray_threads
from .shape_widths import design_bbox_mm, filled_shape_widths, stitched_shapes_mm, unsewable_satins
from .watermark import watermark_png

log = logging.getLogger(__name__)

PX_PER_MM = 96 / 25.4
VECTOR_EXTS = {".svg", ".pdf", ".eps"}
RASTER_EXTS = {".png", ".jpg", ".jpeg"}
FONT_EXTS = {".ttf", ".otf"}
BUNDLE_FORMATS = ("dst", "pes", "exp", "jef")
# Thread weight (the CLI's `document set-thread-weight`): regular embroidery thread is
# 40 weight; the CLI picks finer 60 weight for a colour with small lettering or fine
# detail, and says 3 mm is the smallest lettering even that can sew.
REGULAR_WEIGHT = 40
FINE_MIN_TEXT_MM = 3.0
# Where the zip keeps the copies for customers who only have regular thread.
REGULAR_FOLDER = "only 40 weight thread"
# Common hoop sizes in mm (Brother/Janome/Tajima/Barudan/Melco ranges).
HOOPS_MM = [(100, 100), (130, 180), (160, 260), (200, 200), (200, 300), (300, 300), (360, 360)]
# Space between the artwork and lettering under it: at least 5 mm, more for
# tall letters, so the text reads as its own line rather than part of the badge.
TEXT_GAP_MIN_MM = 5.0
TEXT_GAP_RATIO = 0.4


def text_gap_mm(cap_height_mm: float) -> float:
    return max(TEXT_GAP_MIN_MM, TEXT_GAP_RATIO * cap_height_mm)
# Which filled shapes are planned as satin (services/shape_widths.py): mean
# width up to the satin limit, and no point wider than a machine stitch can
# span. Standard: 7 mm (embroidery-digitization skill §2) and 9 mm at the
# widest point (a 9 x 19 mm block planned as satin sewed 9.7 mm stitches).
# 3D puff: `tools puff` warns over 7, splits over 10 and refuses over 20 mm
# itself, and sews whatever stays a fill flat.
SATIN_LIMITS_MM = {"standard": {"mean": 7.0, "inscribed": 9.0},
                   "3d_puff": {"mean": 12.0, "inscribed": 20.0}}
# 3D puff columns must be 3-7 mm wide (3d-puff skill). A size suggestion aims a
# little above the minimum so tapered ends still clear the engine's check.
PUFF_MIN_MM = 3.0
PUFF_TARGET_MM = 4.0
HOOP_MARGIN_MM = 10.0  # pull compensation and the frame's edge
DEFAULT_TEXT_COLOR = "#000000"
# AI redraw (Vectorize Artwork Upgrade with the Unlimited-SVG service on). The
# redraw is checked against the customer's picture as a render this many pixels
# on its long side.
REDRAW_RENDER_PX = 1024
# An SVG that only wraps a picture is drawn this many pixels on its long side, then traced.
PICTURE_SVG_PX = 2000
# The redraw must match the customer's picture: at least this share overall,
# and no patch more than this far off (services/redraw_svg.py, `agreement`).
# Set from six test logos on 2026-12-18: faithful redraws scored 1.00 / 0.04 or
# better, the two where the model moved or recoloured a part 0.96 / 0.53 and up.
REDRAW_MIN_MATCH = 0.90
REDRAW_MAX_PATCH_MISS = 0.25
# The redraw is sewn from its own shapes (never traced again). A wide fill
# hidden under a later shape is cut away where at least this much of it is
# covered, so big colour areas don't sew twice; less than this sews on top.
REDRAW_KNOCKOUT_MIN_MM2 = 25.0
REDRAW_MIN_JUMP_MM = 0.5     # a longer move between two shapes of a redraw is trimmed, not walked
STRAY_FIX_ROUNDS = 2         # times the final check may add trims and look again
STRAY_NEAR_MM = 0.8          # an element this close to where a stray thread starts gets the trim
LETTER_MIN_MM = 0.9          # thinnest lettering stroke sewn as satin (the engine's limit is 0.8)
LETTER_MAX_GROW_MM = 0.2     # most a letter is thickened, each side

_job_slots: threading.BoundedSemaphore | None = None


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class DigitizeError(Exception):
    """A failure with a message fit for the customer, plus detail for staff."""

    def __init__(self, customer_message: str, detail: str = "", retry: dict | None = None):
        super().__init__(detail or customer_message)
        self.customer_message = customer_message
        self.detail = detail
        # sizes or modes the customer can try instead, shown on the failure page
        self.retry = retry


class CliError(DigitizeError):
    # cli-anything-inkstitch exit codes (SKILL.md, "Rules for agents" 1)
    MEANINGS = {1: "usage or input error", 2: "project or SVG error",
                3: "Ink/Stitch engine error", 4: "validation failure"}

    def __init__(self, step: str, code: int, message: str):
        meaning = self.MEANINGS.get(code, f"exit {code}")
        super().__init__(
            "We couldn't turn this artwork into stitches automatically. "
            "Try a cleaner file or a larger size, or contact us and we'll digitize it by hand.",
            f"{step}: {meaning}: {message}")
        self.step, self.code = step, code


# ---------------------------------------------------------------------------
# Workspace and CLI runner
# ---------------------------------------------------------------------------
@dataclass
class Workspace:
    root: Path

    @classmethod
    def for_job(cls, jobs_root: Path, job_id: str) -> "Workspace":
        ws = cls((jobs_root / job_id).resolve())
        (ws.root / "input").mkdir(parents=True, exist_ok=True)
        (ws.root / "work").mkdir(exist_ok=True)
        (ws.root / "out").mkdir(exist_ok=True)
        return ws

    @property
    def input(self) -> Path:
        return self.root / "input"

    @property
    def work(self) -> Path:
        return self.root / "work"

    @property
    def out(self) -> Path:
        return self.root / "out"

    @property
    def project(self) -> Path:
        return self.work / "design.inkstitch-cli.json"

    def find_input(self, stem: str) -> Path | None:
        matches = sorted(self.input.glob(f"{stem}.*"))
        return matches[0] if matches else None

    def start_over(self) -> None:
        """Empty work/ and out/ (the uploads stay) so the job can be run again."""
        for folder in (self.work, self.out):
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True, exist_ok=True)

    def remove(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


@dataclass
class CliRunner:
    cli_bin: str
    cwd: Path
    timeout: int = 300
    log: list[dict] = field(default_factory=list)

    def run(self, step: str, args: list[str], *, check: bool = True) -> dict:
        """Run `cli-anything-inkstitch --json <args>` and return its JSON payload."""
        cmd = [self.cli_bin, "--json", *args]
        started = time.monotonic()
        try:
            proc = subprocess.run(cmd, cwd=self.cwd, capture_output=True, text=True,
                                  timeout=self.timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            self._record(step, args, None, started, "timeout")
            raise CliError(step, -1, f"timed out after {self.timeout}s") from exc
        except FileNotFoundError as exc:
            self._record(step, args, None, started, "cli not installed")
            raise CliError(step, -1, f"{self.cli_bin} not found on PATH") from exc

        payload = _parse_json(proc.stdout)
        error = payload.get("error") if isinstance(payload, dict) else None
        self._record(step, args, proc.returncode, started,
                     (error or {}).get("message") if error else None)
        if check and (proc.returncode != 0 or error):
            message = (error or {}).get("message") or proc.stderr.strip()[-2000:] or "no output"
            raise CliError(step, proc.returncode, message)
        return payload if isinstance(payload, dict) else {"result": payload}

    def _record(self, step: str, args: list[str], code: int | None, started: float,
                note: str | None) -> None:
        self.log.append({"step": step, "args": args, "exit": code,
                         "seconds": round(time.monotonic() - started, 2),
                         **({"note": note[:500]} if note else {})})


def _parse_json(stdout: str) -> Any:
    text = stdout.strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Some commands print progress lines first; the payload is the last JSON document.
        start = text.rfind("\n{")
        if start != -1:
            try:
                return json.loads(text[start + 1:])
            except json.JSONDecodeError:
                pass
        return {"raw": text[-2000:]}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TextSpec:
    text: str
    font_path: Path
    height_mm: float
    letter_spacing_pct: float | None
    merge_joins: bool
    puff: bool  # False for uploaded fonts: they sew as flat satin
    color: str = DEFAULT_TEXT_COLOR


@dataclass(frozen=True)
class JobSpec:
    job_id: str
    mode: str  # "standard" | "3d_puff"
    output_format: str
    width_mm: float
    height_mm: float
    artwork: Path | None
    artwork_kind: str | None  # "vector" | "raster"
    color_overrides: dict[str, str]
    text: TextSpec | None
    vectorize_upgrade: bool
    title: str = "Your design"   # the name on the worksheet

    @property
    def puff(self) -> bool:
        return self.mode == "3d_puff"


def build_spec(job: dict, ws: Workspace, catalog: FontCatalog, fonts_dir: Path) -> JobSpec:
    artwork = ws.find_input("artwork")
    kind = None
    if artwork is not None:
        ext = artwork.suffix.lower()
        kind = "vector" if ext in VECTOR_EXTS else "raster" if ext in RASTER_EXTS else None
        if kind is None:
            raise DigitizeError("That file type isn't supported. Please upload SVG, PDF, EPS, PNG or JPG.")

    text = None
    tp = job.get("text_params") or None
    if tp and (tp.get("text") or "").strip():
        if tp.get("font_source") == "custom":
            font_path = ws.find_input("custom_font")
            if font_path is None:
                raise DigitizeError("The uploaded font file is missing. Please upload it again.")
            merge, puff = False, False
        else:
            font = catalog.fonts.get(tp.get("font_id") or "")
            if font is None:
                raise DigitizeError("Please choose a font from the list.")
            font_path, merge, puff = font.path(fonts_dir), font.merge_joins, font.puff_compatible
        text = TextSpec(text=tp["text"].strip(), font_path=font_path.resolve(),
                        height_mm=float(tp.get("height_mm") or 10),
                        letter_spacing_pct=tp.get("letter_spacing_pct"),
                        merge_joins=merge, puff=puff and job["mode"] == "3d_puff",
                        color=svg_colors.normalize(str(tp.get("color") or "")) or DEFAULT_TEXT_COLOR)

    if artwork is None and text is None:
        raise DigitizeError("Please upload artwork or type some text to stitch.")

    return JobSpec(
        job_id=job["id"], mode=job["mode"], output_format=job["output_format"],
        width_mm=float(job["target_width_mm"]), height_mm=float(job["target_height_mm"]),
        artwork=artwork.resolve() if artwork else None, artwork_kind=kind,
        color_overrides=job.get("color_overrides") or {}, text=text,
        vectorize_upgrade=bool(job.get("vectorize_upgrade")),
        title=(Path(job.get("artwork_filename") or "").stem or "Your design")[:60],
    )


def choose_hoop(width_mm: float, height_mm: float) -> tuple[int, int]:
    """Smallest common hoop the design fits with a margin, either way round."""
    width_mm, height_mm = width_mm + HOOP_MARGIN_MM, height_mm + HOOP_MARGIN_MM
    for hw, hh in sorted(HOOPS_MM, key=lambda s: s[0] * s[1]):
        if (width_mm <= hw and height_mm <= hh) or (width_mm <= hh and height_mm <= hw):
            return hw, hh
    return HOOPS_MM[-1]


def blank_canvas_svg(width_mm: float, height_mm: float) -> str:
    """A px-unit document (viewBox = width/height at 96 px/in), as the CLI prefers."""
    w, h = width_mm * PX_PER_MM, height_mm * PX_PER_MM
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.3f}" height="{h:.3f}" '
            f'viewBox="0 0 {w:.3f} {h:.3f}"></svg>\n')


# ---------------------------------------------------------------------------
# The pipeline
# ---------------------------------------------------------------------------
@dataclass
class DigitizeResult:
    preview_png: Path
    stitch_file: Path
    metadata: dict
    warnings: list[str]
    digitizer: "Digitizer"   # makes the all-formats zip once the preview is out


class Digitizer:
    def __init__(self, spec: JobSpec, ws: Workspace, runner: CliRunner, inkscape_bin: str = "inkscape",
                 settings: Settings | None = None, on_stage: Callable[[str], None] | None = None):
        self.spec, self.ws, self.cli, self.inkscape_bin = spec, ws, runner, inkscape_bin
        # told the name of each stage of run() as it starts (the customer's progress bar)
        self.on_stage = on_stage
        # only the AI redraw needs settings (the service address and the fonts folder)
        self.settings = settings
        self.redraw_used = False
        self.redraw: redraw_svg.CleanRedraw | None = None   # set once its shapes are open
        self.P = str(ws.project)
        self.warnings: list[str] = []
        self.strays: list | None = None     # what the final check found (None: it didn't run)
        self._exported: dict | None = None
        self.lettering: list[dict] = []
        self.puff_ids: set[str] = set()
        self.puff_shaded = False
        self.flat_parts = 0
        self.thread: dict | None = None     # `document set-thread-weight`'s answer (None: not picked)
        self.extras: dict[str, Path] = {}   # files made with the zip: "worksheet", "regular_thread"

    # -- helpers -------------------------------------------------------------
    def _elements(self) -> list[dict]:
        payload = self.cli.run("element list", ["element", "list", "--project", self.P, "--refresh"])
        return payload.get("elements", [])

    def _ids(self, stitch_type: str, elements: list[dict] | None = None) -> list[str]:
        return [e["id"] for e in (elements if elements is not None else self._elements())
                if e.get("stitch_type") == stitch_type and e.get("id")]

    # -- steps ---------------------------------------------------------------
    def prepare_document(self) -> tuple[float, float]:
        """Open (or trace) the artwork into the project. Returns the art box in mm."""
        s = self.spec
        art_box_h = s.height_mm
        if s.text and s.artwork:
            text_block = s.text.height_mm * 1.4 + text_gap_mm(s.text.height_mm)
            art_box_h = max(s.height_mm - text_block, s.height_mm * 0.4)

        if s.artwork is None:
            svg = self.ws.work / "design.svg"
            svg.write_text(blank_canvas_svg(s.width_mm, s.height_mm))
            self.cli.run("document open", ["document", "open", "--project", self.P, "--svg", str(svg)])
            return 0.0, 0.0

        if s.artwork_kind == "raster":
            return self._trace_raster(s.width_mm, art_box_h)

        svg = self.ws.work / "design.svg"
        src = s.artwork
        if src.suffix.lower() in (".pdf", ".eps"):
            src = self._convert_to_svg(src)
        data = src.read_bytes()
        try:
            data = svg_colors.apply_color_overrides(data, s.color_overrides)
        except Exception as exc:  # malformed SVG
            raise DigitizeError("We couldn't read this SVG file. Please export it again and re-upload.",
                                str(exc)) from exc
        svg.write_bytes(data)

        picture = svg_colors.picture_size(data)
        if picture is not None:
            # An SVG wrapped round a PNG/JPG has no shapes to sew: trace the picture.
            self.spec = replace(s, artwork=self._picture_svg_to_png(svg, *picture), artwork_kind="raster")
            return self._trace_raster(s.width_mm, art_box_h)

        self.cli.run("document open", ["document", "open", "--project", self.P, "--svg", str(svg)])
        # Illustrator exports: ids, CSS-class fills, stroke-outline rings as satins (SKILL rule 9)
        self.cli.run("document prep", ["document", "prep", "--project", self.P,
                                       "--illustrator-rings", "satin"])
        resized = self.cli.run("document resize", ["document", "resize", "--project", self.P,
                                                   "--fit", f"{s.width_mm:g}x{art_box_h:g}"])
        return _size_after(resized, (s.width_mm, art_box_h))

    def _convert_to_svg(self, src: Path) -> Path:
        out = self.ws.work / "converted.svg"
        cmd = [self.inkscape_bin, str(src), "--export-type=svg", "--export-plain-svg",
               f"--export-filename={out}"]
        started = time.monotonic()
        proc = subprocess.run(cmd, cwd=self.ws.work, capture_output=True, text=True,
                              timeout=self.cli.timeout, check=False)
        self.cli.log.append({"step": "inkscape convert", "args": cmd[1:], "exit": proc.returncode,
                             "seconds": round(time.monotonic() - started, 2)})
        if proc.returncode != 0 or not out.exists():
            raise DigitizeError("We couldn't read this PDF/EPS file. Please try an SVG export instead.",
                                proc.stderr[-2000:])
        return out

    def _picture_svg_to_png(self, svg: Path, width: float, height: float) -> Path:
        """Draw an SVG that holds a picture as a PNG on white, PICTURE_SVG_PX on its long side."""
        out = self.ws.work / "picture.png"
        side = "--export-width" if width >= height else "--export-height"
        cmd = [self.inkscape_bin, str(svg), "--export-type=png", f"--export-filename={out}",
               f"{side}={PICTURE_SVG_PX}", "--export-background=#ffffff", "--export-background-opacity=1"]
        started = time.monotonic()
        proc = subprocess.run(cmd, cwd=self.ws.work, capture_output=True, text=True,
                              timeout=self.cli.timeout, check=False)
        self.cli.log.append({"step": "inkscape picture svg", "args": cmd[1:], "exit": proc.returncode,
                             "seconds": round(time.monotonic() - started, 2)})
        if proc.returncode != 0 or not out.exists():
            raise DigitizeError("This SVG holds a picture we couldn't open. Please upload the picture "
                                "itself (PNG or JPG) instead.", proc.stderr[-2000:])
        return out

    def _trace_raster(self, box_w: float, box_h: float) -> tuple[float, float]:
        s = self.spec
        if s.vectorize_upgrade:
            redraw = self._ai_redraw(s.artwork)
            if redraw is not None:
                return self._open_redraw(redraw, box_w, box_h)
        with Image.open(s.artwork) as im:
            px_w, px_h = im.size
        # import-image takes one of width/height; pick the side that limits the fit
        if px_w / px_h >= box_w / box_h:
            size_args, size = ["--width-mm", f"{box_w:g}"], (box_w, box_w * px_h / px_w)
        else:
            size_args, size = ["--height-mm", f"{box_h:g}"], (box_h * px_w / px_h, box_h)

        args = ["document", "import-image", "--project", self.P, "--image", str(s.artwork),
                *size_args, "--svg-out", str(self.ws.work / "design.svg"), "--background", "auto"]
        if s.vectorize_upgrade:
            # Paid upgrade: cleaner trace (fewer colours, specks and slivers merged,
            # smoother outlines).
            args += ["--colors", "5", "--min-area-mm2", "2", "--min-width-mm", "1",
                     "--simplify-mm", "0.1"]
        elif s.puff:
            self.warnings.append(
                "3D puff works best with clean vector artwork. This JPG/PNG was traced automatically; "
                "edges may be less crisp than with a vector file or the Vectorize Artwork Upgrade.")
        self.cli.run("document import-image", args)
        return size

    def _open_redraw(self, redraw: redraw_svg.CleanRedraw, box_w: float, box_h: float) -> tuple[float, float]:
        """Open the AI redraw's own shapes, the way an uploaded SVG is opened.

        Tracing a render of it again (what this did at first) gave the engine
        stair-stepped outlines, and letters under a millimetre wide came out
        ragged or were lost. Its shapes are already clean curves.
        """
        (self.ws.work / "design.svg").write_bytes(redraw.sewing_svg)
        self.cli.run("document open", ["document", "open", "--project", self.P,
                                       "--svg", str(self.ws.work / "design.svg")])
        self.cli.run("document prep", ["document", "prep", "--project", self.P,
                                       "--illustrator-rings", "satin"])
        resized = self.cli.run("document resize", ["document", "resize", "--project", self.P,
                                                   "--fit", f"{box_w:g}x{box_h:g}"])
        self.redraw = redraw
        edited = self._set_lettering_fonts(redraw, resized.get("scale"))
        edited = self._thicken_lettering(redraw) or edited
        if edited:
            # The file was changed outside the CLI; opening it again tells the CLI the change is ours.
            self.cli.run("document open", ["document", "open", "--project", self.P,
                                           "--svg", str(self.ws.work / "design.svg")])
        return _size_after(resized, (box_w, box_h))

    def _set_lettering_fonts(self, redraw: redraw_svg.CleanRedraw, px_per_unit: Any) -> bool:
        """Sew each level line of rebuilt lettering in the shipped embroidery font closest to it.

        Those fonts were digitized by hand, so their letters sew cleaner than
        ones planned from an outline. A line stays an outline when no font that
        sews at its size looks enough like the customer's letters
        (services/stitch_fonts.py). `px_per_unit` is `document resize`'s scale.
        """
        settings = self.settings
        if (settings is None or not settings.stitch_fonts_dir or not redraw.lines
                or not isinstance(px_per_unit, (int, float)) or px_per_unit <= 0):
            return False
        svg, project = self.ws.work / "design.svg", self.P
        scratch = self.ws.work / "font-trials"
        colours: list[tuple[str, str]] = []
        for line, report in zip(redraw.lines, redraw.lettering):
            started = time.monotonic()
            try:
                choice, tried = stitch_fonts.choose(
                    line, float(px_per_unit), float(report.get("match") or 0.0), cli=self.cli, scratch=scratch,
                    make_runner=lambda folder: CliRunner(self.cli.cli_bin, folder, self.cli.timeout),
                    fonts_dir=settings.stitch_fonts_dir)
            except Exception as exc:  # choosing a font must never cost the lettering it already has
                log.exception("lettering font choice failed for %s", self.spec.job_id)
                choice, tried = None, [("error", repr(exc)[:200])]
            self.cli.log.append({"step": "lettering font", "text": line.text, "outline_match": report.get("match"),
                                 "picked": choice.font if choice else None, "tried": tried[:8],
                                 "seconds": round(time.monotonic() - started, 2)})
            if choice is None:
                continue
            composed = self.cli.run("font compose", [
                "font", "compose", "--project", project, "--font", choice.font, "--text", line.text,
                "--height-mm", f"{choice.height_mm:g}", "--at-mm", f"{choice.at_mm[0]:g},{choice.at_mm[1]:g}"])
            for element_id in line.ids or [line.id]:
                self.cli.run("element delete", ["element", "delete", "--project", project, "--id", element_id])
            line.ids = []   # nothing of the outline is left to thicken
            colours.append((composed["group"], line.fill))
            report.update(stitch_font=choice.font, stitch_font_match=choice.match)
            if choice.tiny and not any("60 wt" in w for w in self.warnings):
                self.warnings.append(
                    "The small lettering is set in a font made for tiny letters. It sews cleanly with "
                    "thin 60 wt thread; with standard 40 wt thread it may fill in.")
        shutil.rmtree(scratch, ignore_errors=True)
        # The fonts carry no thread colour and the CLI has no command to set one, so it is
        # written into the file (the caller opens the file again: see _open_redraw).
        for group, colour in colours:
            stitch_fonts.colour_group(svg, group, colour)
        return bool(colours)

    def _thicken_lettering(self, redraw: redraw_svg.CleanRedraw) -> bool:
        """Bring rebuilt lettering up to the thinnest stroke a satin column can sew.

        Each letter is planned on its own, and the engine sews a stroke under
        0.8 mm as one line of running stitch: on a badge the three S's of
        "RIVERSIDE ROASTERS" (0.68 mm) came out as thin lines between satin
        letters. A digitizer would thicken the word, so a line whose typical
        letter is under LETTER_MIN_MM is grown evenly, every letter by the same
        amount, at most LETTER_MAX_GROW_MM a side. True when the file was changed.
        """
        svg = self.ws.work / "design.svg"
        try:
            widths = filled_shape_widths(svg)
        except Exception as exc:  # unreadable geometry: sew the letters as drawn
            log.warning("lettering widths failed for %s: %s", self.spec.job_id, exc)
            return False
        changed = False
        for line in redraw.lines:
            means = sorted(widths[i]["mean"] for i in line.ids if i in widths)
            # The middle letter speaks for the line: a full stop measures half its width.
            stroke = means[len(means) // 2] if means else LETTER_MIN_MM
            if stroke >= LETTER_MIN_MM:
                continue
            grow = min(LETTER_MAX_GROW_MM, (LETTER_MIN_MM - stroke) / 2)
            done = redraw_svg.thicken(svg, line.ids, grow * PX_PER_MM)
            self.cli.log.append({"step": "thicken lettering", "text": line.text, "stroke_mm": stroke,
                                 "grow_mm": round(grow, 3), "letters": len(done)})
            changed = changed or bool(done)
        if changed and not any("slightly bolder" in w for w in self.warnings):
            self.warnings.append(
                "Some lettering in this design is very thin at this size. It was made slightly bolder "
                "so it sews as solid stitches; a larger size keeps it closer to your artwork.")
        return changed

    def _layer_redraw(self) -> None:
        """Make the redraw's stacked colour areas sew once each.

        The model paints like a drawing program: a disc, then a tree on it.
        Sewn as drawn that is thread on thread. The engine cuts each wide fill
        back under what covers it. Narrow shapes (a border ring, a stem) are
        left whole: they sew as satin columns, and a notch where a ribbon
        crosses one would turn it into a patchy fill.
        """
        limit = SATIN_LIMITS_MM[self.spec.mode]
        try:
            widths = filled_shape_widths(self.ws.work / "design.svg")
        except Exception as exc:  # unreadable geometry: sew as drawn
            log.warning("shape widths failed for %s: %s", self.spec.job_id, exc)
            return
        wide = [i for i, w in widths.items()
                if w["mean"] > limit["mean"] or w["inscribed"] > limit["inscribed"]]
        if not wide:
            return
        args = ["tools", "auto-knockout", "--project", self.P, "--min-area-mm2", f"{REDRAW_KNOCKOUT_MIN_MM2:g}"]
        for element_id in wide:
            args += ["--id", element_id]
        self.cli.run("tools auto-knockout", args)

    def _ai_redraw(self, artwork: Path) -> redraw_svg.CleanRedraw | None:
        """The picture redrawn by the Unlimited-SVG model, cleaned and checked.

        None when the service is off, asleep too long or cut off, or when the
        redraw doesn't match the picture. None means "trace the customer's own
        file", exactly as before the service existed, so nothing here may fail
        the job. The reason goes in the pipeline log.
        """
        settings = self.settings
        if settings is None or not ai_vectorizer.enabled(settings):
            return None
        started = time.monotonic()
        entry: dict[str, Any] = {"step": "ai redraw", "used": False}
        try:
            reply = ai_vectorizer.redraw(artwork, settings)
            entry.update(tokens=reply.get("tokens"), model_seconds=reply.get("seconds"))
            with Image.open(artwork) as im:
                source = im.copy()
            (self.ws.work / "redraw-raw.svg").write_text(reply["svg"], encoding="utf-8")
            cleaned = redraw_svg.clean_redraw(reply["svg"], source, settings.fonts_dir)
            svg = self.ws.work / "redraw.svg"
            svg.write_bytes(cleaned.svg)
            png = self._render_png(svg, cleaned.width, cleaned.height)
            with Image.open(png) as rendered:
                match, patch_miss = redraw_svg.agreement(source, rendered)
            entry.update(match=round(match, 3), worst_patch_miss=round(patch_miss, 3),
                         lettering=cleaned.lettering, colors=cleaned.colors)
            if match < REDRAW_MIN_MATCH or patch_miss > REDRAW_MAX_PATCH_MISS:
                raise redraw_svg.RedrawRejected("the redraw doesn't match the picture")
        except (ai_vectorizer.VectorizerUnavailable, redraw_svg.RedrawRejected) as exc:
            entry["note"] = str(exc)[:500]
            return None
        except Exception as exc:  # a bug here must cost the redraw, never the order
            log.exception("ai redraw failed for %s", self.spec.job_id)
            entry["note"] = repr(exc)[:500]
            return None
        finally:
            entry["seconds"] = round(time.monotonic() - started, 2)
            self.cli.log.append(entry)

        entry["used"] = self.redraw_used = True
        if cleaned.lettering:
            self.warnings.append(
                "The lettering in this picture was set again in a similar font so it sews cleanly. "
                "Please check it against your artwork before you order.")
        if cleaned.shaded:
            self.warnings.append(
                "Shading was simplified: each shaded area sews in one thread colour.")
        return cleaned

    def _render_png(self, svg: Path, width: float, height: float) -> Path:
        """The cleaned redraw as a PNG on white, REDRAW_RENDER_PX on its long side."""
        out = svg.with_suffix(".png")
        side = "--export-width" if width >= height else "--export-height"
        cmd = [self.inkscape_bin, str(svg), "--export-type=png", f"--export-filename={out}",
               f"{side}={REDRAW_RENDER_PX}", "--export-background=#ffffff", "--export-background-opacity=1"]
        proc = subprocess.run(cmd, cwd=self.ws.work, capture_output=True, text=True,
                              timeout=self.cli.timeout, check=False)
        if proc.returncode != 0 or not out.exists():
            raise redraw_svg.RedrawRejected(f"couldn't render the redraw: {proc.stderr[-500:]}")
        return out

    def set_context(self) -> None:
        s = self.spec
        hw, hh = choose_hoop(s.width_mm, s.height_mm)
        self.cli.run("document set-hoop", ["document", "set-hoop", "--project", self.P,
                                           "--width-mm", str(hw), "--height-mm", str(hh)])
        intent = ("3D puff over 3 mm foam, ordered online" if s.puff
                  else "flat embroidery, ordered online")
        self.cli.run("document set-context", [
            "document", "set-context", "--project", self.P, "--material", "woven garment (unspecified)",
            "--stretch", "low", "--thread", "polyester", "--intent", intent])

    def plan_design(self) -> stitch_decisions.Plan | None:
        """Read the artwork as a digitizer would (services/stitch_decisions.py)
        and redraw what the plan changes: borders as their rim, sewn after the
        shapes they surround; hidden shapes dropped; fills cut away under the
        fills sewn over them; a centred shape that needs it cut into two
        mirrored halves. None when the artwork can't be read or
        the decisions are switched off: every step after this then works as it
        did before the plan existed, so nothing here may fail the job."""
        if self.settings is not None and not self.settings.stitch_decisions:
            return None
        svg = self.ws.work / "design.svg"
        started = time.monotonic()
        try:
            limit = SATIN_LIMITS_MM[self.spec.mode]
            plan = stitch_decisions.plan_design(svg, (limit["mean"], limit["inscribed"]))
            changed: list[str] = []
            if plan.restructures:
                data, changed = stitch_decisions.restructure(svg.read_bytes(), plan)
                if changed:
                    backup = svg.with_name("design-as-drawn.svg")
                    shutil.copyfile(svg, backup)
                    svg.write_bytes(data)
                    try:
                        # the CLI refuses a design edited outside it until it is re-opened
                        self.cli.run("document open (redrawn)", ["document", "open", "--project", self.P,
                                                                 "--svg", str(svg), "--force"])
                    except CliError:
                        shutil.copyfile(backup, svg)
                        self.cli.run("document open (as drawn)", ["document", "open", "--project", self.P,
                                                                  "--svg", str(svg), "--force"])
                        raise
        except Exception as exc:
            log.warning("stitch decisions skipped for %s: %s", self.spec.job_id, exc)
            self.cli.log.append({"step": "stitch decisions", "skipped": repr(exc)[:500]})
            return None
        self.cli.log.append({"step": "stitch decisions", "seconds": round(time.monotonic() - started, 2),
                             "redrawn": changed, "shapes": plan.log()})
        return plan

    def assign_stitches(self) -> None:
        s = self.spec
        if s.artwork is None:
            return
        plan = None
        if self.redraw is not None:
            # The AI redraw is layered and ordered by its own rules (_layer_redraw,
            # --keep-order below); the plan would redraw and reorder it again.
            self._layer_redraw()
        else:
            plan = self.plan_design()
        # Narrow filled shapes become satin columns; thick ones stay fills.
        # shapes-to-satin's own wide-as-fill rule keeps discs and wedges as fills
        # but satins an even-width background (a 56 mm wide satin), so choose here.
        limit = SATIN_LIMITS_MM[s.mode]
        try:
            widths = filled_shape_widths(self.ws.work / "design.svg")
        except Exception as exc:  # unreadable geometry: leave every shape a fill
            log.warning("shape widths failed for %s: %s", s.job_id, exc)
            widths = {}
        self.cli.log.append({"step": "measure shapes", "widths_mm": widths})
        self.widths = widths
        borders = [b.id for b in plan.by_role("border") if b.id in widths] if plan else []
        satin_ids = [i for i, w in widths.items() if i not in borders
                     and w["mean"] <= limit["mean"] and w["inscribed"] <= limit["inscribed"]]
        if borders:
            # A border's corners are wider than its sides, which shapes-to-satin
            # reads as "width doubles: a fill". It is a border: satin, mitred.
            self.cli.run("tools shapes-to-satin (borders)", [
                "tools", "shapes-to-satin", "--project", self.P, "--ids", ",".join(borders),
                "--fabric", "standard", "--no-wide-as-fill"], check=False)
        if satin_ids:
            args = ["tools", "shapes-to-satin", "--project", self.P,
                    "--ids", ",".join(satin_ids), "--fabric", "standard"]
            if self.redraw is not None:
                # The redraw is layered: a word sits on a pale band that sits on a ring.
                # Left to gather each thread into one block, the tool moved the word next
                # to the ring of its colour, and the band then sewed over it (2026-12-19).
                args.append("--keep-order")
            self.cli.run("tools shapes-to-satin", args)
            self._drop_unsewable_satins()
        if plan:
            self._apply_plan(plan)
        runs = self._ids("running_stitch")
        if len(runs) > 1:
            self.cli.run("tools auto-run", ["tools", "auto-run", "--project", self.P,
                                            "--ids", ",".join(runs)])

    def _apply_plan(self, plan: stitch_decisions.Plan) -> None:
        """The plan's settings, through the CLI. Each step is optional: a tool
        that refuses costs that refinement, not the order."""
        elements = self._elements()
        # Lines drawn with body sew as satin columns, not as one thread.
        # (The CLI lists a wide single line as a satin already, but the engine
        # sews it as a run until it has two rails: logo.svg's 3 mm bar.)
        present = {e.get("id") for e in elements}
        thick = [i for i in plan.thick_lines if i in present]
        if thick:
            self.cli.run("tools convert-to-satin", ["tools", "convert-to-satin", "--project", self.P,
                                                    "--ids", ",".join(thick)], check=False)
        # Each fill's stitch direction (one call per angle: the CLI sets one
        # value on many ids at once).
        fills = set(self._ids("auto_fill", elements))
        by_angle: dict[float, list[str]] = {}
        for shape_id, angle in plan.angles.items():
            if shape_id in fills:
                by_angle.setdefault(angle, []).append(shape_id)
        for angle, ids in sorted(by_angle.items()):
            self.cli.run("params set (fill angle)", ["params", "set", "--project", self.P, "--ids", ",".join(ids),
                                                     "--angle", f"{angle:g}"], check=False)
        # The fabric's starting points on everything: fill underlay rows and
        # pull compensation, satin underlay and spacing by each column's width
        # (embroidery-digitization skill, section 13). Until the order form asks
        # what the design goes on, that is the CLI's "standard" woven fabric.
        self.cli.run("document set-fabric", ["document", "set-fabric", "standard", "--project", self.P],
                     check=False)
        # ...except pull compensation on fills. The engine rebuilds a fill row by
        # row for any value above zero: the wolf sample planned in 61 s with the
        # fabric's 0.2 mm and in 6 s without (2026-12-19), and a preview plans
        # the design several times. `overlap_colours` closes the same gaps
        # between colours by growing the shapes instead.
        still_fills = self._ids("auto_fill")
        if still_fills:
            self.cli.run("params set (fill pull compensation off)", [
                "params", "set", "--project", self.P, "--ids", ",".join(still_fills),
                "--pull-compensation-mm", "0"], check=False)
        self.cli.run("params auto-spacing", ["params", "auto-spacing", "--project", self.P], check=False)
        self.cli.run("tools wide-satins", ["tools", "wide-satins", "--project", self.P], check=False)
        self.planned = True
        self.has_border = bool(plan.by_role("border"))

    def overlap_colours(self) -> None:
        """Grow each fill a little under the colours sewn after it, so the pull
        of the stitches can't open a line of bare fabric where two colours
        meet. Run once the order is final (the tool reads it)."""
        if getattr(self, "planned", False):
            self.cli.run("tools auto-overlap", ["tools", "auto-overlap", "--project", self.P], check=False)

    def _drop_unsewable_satins(self) -> None:
        """Take out satin slivers that would make the engine fail the whole design."""
        try:
            slivers = unsewable_satins(self.ws.work / "design.svg")
        except Exception as exc:  # unreadable geometry: let the engine's own checks speak
            log.warning("satin check failed for %s: %s", self.spec.job_id, exc)
            return
        if slivers:
            self.cli.log.append({"step": "drop unsewable satins", "ids": slivers})
        for element_id in slivers:
            self.cli.run("element delete", ["element", "delete", "--project", self.P, "--id", element_id])

    def add_text(self, art_size: tuple[float, float]) -> list[str]:
        """Set the text as satin columns. Returns ids of the columns that may puff."""
        s, t = self.spec, self.spec.text
        if t is None:
            return []
        before = {e["id"] for e in self._elements()}
        self._check_lettering(t, min(t.height_mm, s.height_mm) if s.artwork is None else t.height_mm)
        if s.artwork is None:
            cx, cy = s.width_mm / 2, s.height_mm / 2
            height = min(t.height_mm, s.height_mm)
        else:
            height = t.height_mm
            try:
                box = design_bbox_mm(self.ws.work / "design.svg")
            except Exception as exc:
                log.warning("artwork bbox failed for %s: %s", s.job_id, exc)
                box = None
            if box is None:  # fall back to the size the artwork was fitted to
                box = (0.0, 0.0, art_size[0] or s.width_mm, art_size[1] or s.height_mm)
            # centred under the artwork: --cx-mm/--cy-mm are the text's centre
            cx = (box[0] + box[2]) / 2
            cy = box[3] + text_gap_mm(height) + height / 2
        args = ["tools", "text-to-satin", "--project", self.P, "--font", str(t.font_path),
                "--text", t.text, "--height-mm", f"{height:g}", "--color", t.color,
                "--cx-mm", f"{cx:g}", "--cy-mm", f"{cy:g}"]
        if t.letter_spacing_pct is not None:
            args += ["--letter-spacing-pct", f"{float(t.letter_spacing_pct):g}"]
        if t.merge_joins:
            args.append("--merge-joins")
        self.cli.run("tools text-to-satin", args)
        if not t.puff:
            return []
        elements = self._elements()
        return [i for i in self._ids("satin_column", elements) if i not in before]

    def _check_lettering(self, t: TextSpec, height: float) -> None:
        mode = "3d_puff" if t.puff else "standard"
        try:
            found = check_lettering(t.font_path, t.text, height, mode, t.letter_spacing_pct,
                                    script=t.merge_joins)
        except Exception as exc:  # odd font tables: skip the advice, not the job
            log.warning("lettering check failed for %s: %s", self.spec.job_id, exc)
            return
        self.lettering = [{"kind": f.kind, "chars": f.chars, "size_mm": f.size_mm} for f in found]
        for f in found[:4]:
            self.warnings.append(f.message)

    def order_and_trim(self) -> None:
        # Sequence before puff, never after (3d-puff skill).
        sequence = ["tools", "sequence", "--project", self.P, "--branch"]
        if getattr(self, "has_border", False):
            # A border's columns are planned to sew round the shape in one pass;
            # left to pick an order, the tool hopped across it (wolf: 9 trims
            # became 14). Hide travel where it can, but keep the order.
            sequence.append("--keep-order")
        self.cli.run("tools sequence", sequence)
        args = ["tools", "optimize-trims", "--project", self.P]
        if self.redraw is not None:
            # The tool lets the needle walk any move of 2 mm or less without a cut. Between
            # the letters of a redrawn word that is a thread joining two letters (R to I on
            # a badge; Ruky saw it in the preview, 2026-12-19), so only hair-width moves walk.
            args += ["--min-jump-mm", f"{REDRAW_MIN_JUMP_MM:g}"]
        trimmed = self.cli.run("tools optimize-trims", args)
        walked = [d for d in trimmed.get("decisions") or [] if isinstance(d, dict) and d.get("action") == "strip"]
        self.cli.log.append({"step": "trims", "kept": sum(1 for d in trimmed.get("decisions") or []
                                                           if isinstance(d, dict) and d.get("action") == "keep"),
                             "walked": [{k: d.get(k) for k in ("id", "jump_mm", "reason")} for d in walked][:40]})

    def _thin_shapes(self) -> list[float]:
        """Mean widths (mm) of artwork shapes too thin to puff at this size."""
        if self.spec.artwork is None:
            return []
        return [w["mean"] for w in getattr(self, "widths", {}).values() if 0 < w["mean"] < PUFF_MIN_MM]

    def puff_retry(self) -> dict:
        """What to offer when nothing puffs: Standard Flat at the chosen size, and
        3D puff at a larger size when scaling the artwork up would bring its
        thickest thin shape to PUFF_TARGET_MM without passing the largest size.
        An estimate from the measured shapes, not a promise: the engine checks again."""
        s = self.spec
        retry: dict = {"flat": True}
        # (lettering size is set by the text height, not the design size)
        thin = self._thin_shapes()
        if not thin:
            return retry
        k = PUFF_TARGET_MM / max(thin)
        w, h = s.width_mm * k, s.height_mm * k
        if max(w, h) <= float(pricing_table()["max_side_mm"]) + 1e-6:
            retry["puff"] = {"width_mm": round(w, 1), "height_mm": round(h, 1)}
        return retry

    def apply_puff(self, text_ids: list[str], art_satins: list[str]) -> None:
        candidates = art_satins + [i for i in text_ids if i not in art_satins]
        if not candidates:
            raise DigitizeError("Nothing in this design is shaped for 3D puff. Puff needs bold shapes "
                                "or letters 3-7 mm wide. Try Standard Flat, a larger size or a bolder font.",
                                retry=self.puff_retry())
        ids = ",".join(candidates)
        retry = self.puff_retry()
        too_thin = ("The shapes in this design are too thin or too wide for 3D puff at this "
                    "size (puff needs columns 3-7 mm wide). Try a larger size, a bolder design "
                    "or Standard Flat.")
        if retry.get("puff"):
            too_thin = ("The shapes in this design are too thin for 3D puff at this size "
                        "(puff needs columns 3-7 mm wide). It should puff at the larger size below, "
                        "or you can sew it flat at the size you chose.")
        elif self._thin_shapes():
            too_thin = ("The shapes in this design are too thin or too wide for 3D puff, even at the "
                        "largest size we digitize (puff needs columns 3-7 mm wide). You can sew it "
                        "flat at the size you chose, or try a bolder design.")
        try:
            plan = self.cli.run("tools puff (dry run)", ["tools", "puff", "--project", self.P,
                                                         "--ids", ids, "--dry-run"])
        except CliError as exc:
            # Newer CLI releases refuse outright (exit 1) instead of returning
            # an empty plan when nothing can be puffed.
            if exc.code == 1 and "no column can be puffed" in exc.detail:
                raise DigitizeError(too_thin, exc.detail, retry) from exc
            raise
        columns = [c.get("id") for c in plan.get("columns", []) if c.get("id")]
        if not columns:
            raise DigitizeError(too_thin, json.dumps(plan.get("skipped", []))[:2000], retry)
        self.cli.run("tools puff", ["tools", "puff", "--project", self.P, "--ids", ",".join(columns)])
        elements = self._elements()
        # columns plus the end caps and joins `tools puff` adds (`<id>_puff_cap_start|end`)
        self.puff_ids = {e["id"] for e in elements
                         if e.get("id") in columns or "_puff_cap" in str(e.get("id"))}
        # Everything else sews flat: shapes too wide for a satin column (they
        # stay fills), columns `tools puff` refused, and outlines. Buyers should
        # know before they pay, not when part of a word comes out flat.
        self.flat_parts = sum(1 for e in elements
                              if e.get("stitch_type") and e.get("id") not in self.puff_ids)
        if self.flat_parts:
            self.warnings.append(
                f"Part of this design will sew flat, without foam: {self.flat_parts} shape(s) are too wide "
                "or too thin to puff at this size. In the preview, raised parts have a shadow and flat "
                "parts don't. To raise more of it, try a different size or a bolder design.")

    def pick_thread(self) -> None:
        """Pick each colour's thread weight and space its stitches for it.

        60 weight for a colour with small lettering or fine detail, 40 for the
        rest. Runs once everything that sets spacing is done (size, fabric,
        puff) and before the file is written and checked. Optional: when the
        tool refuses, the design sews as spaced for 40 weight, and the page
        says nothing about weights.
        """
        picked = self.cli.run("document set-thread-weight", [
            "document", "set-thread-weight", "auto", "--project", self.P], check=False)
        if not picked.get("colors") or not picked.get("needle"):
            return
        self.thread = picked
        smallest = min((c["smallest_text_mm"] for c in picked["colors"].values()
                        if c.get("smallest_text_mm")), default=None)
        if smallest is not None and smallest < FINE_MIN_TEXT_MM:
            self.warnings.append(
                f"Some lettering is only {smallest:g} mm tall. That is too small to read clearly even in thin "
                f"60 weight thread; choose a larger size so it is at least {FINE_MIN_TEXT_MM:g} mm tall.")

    @property
    def needs_fine_thread(self) -> bool:
        return self.thread is not None and any(
            c.get("weight", REGULAR_WEIGHT) > REGULAR_WEIGHT for c in self.thread["colors"].values())

    def check(self) -> list[dict]:
        self.cli.run("validate fix", ["validate", "fix", "--project", self.P], check=False)
        findings = self._lint()
        # Long needle-up moves with no trim leave loose thread on the garment
        # (seen after puff caps and between letters). Lint names the element
        # before the move (`after`, lint.py); its fix is `params set --trim_after`.
        untrimmed = sorted({f["after"] for f in findings
                            if f.get("check") == "jump_untrimmed" and f.get("after")})
        if untrimmed:
            self.cli.run("params set (trims)", ["params", "set", "--project", self.P,
                                                "--ids", ",".join(untrimmed), "--trim-after", "true"])
            # Those jumps are trimmed now; nothing else a trim changes is linted. Linting
            # again only refreshed this list (three more engine runs, 4-9 s a job), and the
            # stitch-file check (verify_threads) still reads the finished file after this.
            fixed = set(untrimmed)
            findings = [f for f in findings
                        if not (f.get("check") == "jump_untrimmed" and f.get("after") in fixed)]
        return findings

    def _lint(self) -> list[dict]:
        lint = self.cli.run("validate lint", ["validate", "lint", "--project", self.P], check=False)
        return [f for f in (lint.get("errors") or []) + (lint.get("warnings") or []) if isinstance(f, dict)]

    def preview(self) -> tuple[Path, dict]:
        # The engine's realistic thread render looks like the sewn piece; the
        # plain plan raster (`preview generate --raster`) draws satins as
        # outlines only, so it is the fallback (SKILL.md rule 13).
        png = self.ws.out / "preview.png"
        try:
            self.cli.run("preview realistic", ["preview", "realistic", "--project", self.P,
                                               "--out", str(png), "--dpi", "200",
                                               "--fabric-color", "#ffffff"])
        except CliError as exc:
            log.warning("realistic preview failed for %s: %s", self.spec.job_id, exc.detail)
            svg_out = self.ws.out / "preview.svg"
            gen = self.cli.run("preview generate", ["preview", "generate", "--project", self.P,
                                                    "--out", str(svg_out), "--raster", "--dpi", "200"])
            png = Path(gen.get("raster") or svg_out.with_suffix(".png"))
        if not png.exists():
            raise DigitizeError("We couldn't draw the stitch preview.", "preview PNG missing")
        if png.name == "preview.png":
            self._restore_light_threads(png)
        if self.puff_ids and png.name == "preview.png":
            self._shade_puff(png)
        stats = self.cli.run("preview stats", ["preview", "stats", "--project", self.P])
        self._true_stop_colors(stats)
        return png, stats

    def _design_colors(self) -> list[str]:
        try:
            return svg_colors.list_colors((self.ws.work / "design.svg").read_bytes())
        except (OSError, ValueError) as exc:
            log.warning("design colours unreadable for %s: %s", self.spec.job_id, exc)
            return []

    def _true_stop_colors(self, stats: dict) -> None:
        """The engine reads stop colours off its drawing, where light thread is
        darkened (white shows as pale blue); put the sewn colours back."""
        stops = [c for c in stats.get("color_stops", []) if isinstance(c, dict)]
        fixed = true_stop_colors([c.get("rgb") for c in stops], self._design_colors())
        for stop, color in zip(stops, fixed):
            if color and color.lower() != str(stop.get("rgb") or "").lower():
                stop["rgb"] = color

    def _restore_light_threads(self, png: Path) -> None:
        """Repaint white and near-white thread in its own colour (the engine
        draws it tinted, see light_thread.py). One extra engine render per
        three light colours, only when the design has any."""
        light = [c for c in self._design_colors() if is_light(c)]
        if not light:
            return
        try:
            src = (self.ws.work / "design.svg").read_bytes()
            with Image.open(png) as im:
                size = im.size
            masks = []
            for n in range(0, len(light), len(MARKERS)):
                batch = light[n:n + len(MARKERS)]
                mark_svg = self.ws.work / f"light-mask-{n}.svg"
                mark_svg.write_bytes(svg_colors.paint_by_color(src, dict(zip(batch, MARKERS)), "#000000"))
                mark_project = str(self.ws.work / f"light-mask-{n}.inkstitch-cli.json")
                mark_png = self.ws.out / f"light-mask-{n}.png"
                self.cli.run("document open (light thread mask)", [
                    "document", "open", "--project", mark_project, "--svg", str(mark_svg)])
                self.cli.run("preview realistic (light thread mask)", [
                    "preview", "realistic", "--project", mark_project, "--out", str(mark_png),
                    "--dpi", "200", "--fabric-color", "#000000"])
                render = mark_png.read_bytes()
                for channel, color in enumerate(batch):
                    mask = marker_mask(render, channel, size)
                    if mask is None:
                        log.warning("light thread mask size differs for %s; left as drawn", self.spec.job_id)
                        return
                    masks.append((color, mask))
            png.write_bytes(restore_light_threads(png.read_bytes(), masks))
        except (DigitizeError, OSError, ValueError) as exc:
            log.warning("light thread repaint skipped for %s: %s", self.spec.job_id, exc)

    def _shade_puff(self, png: Path) -> None:
        """Render the design again with puff parts white and the rest black (same
        geometry, so the same crop), and use it to light the raised parts."""
        try:
            src = self.ws.work / "design.svg"
            mask_svg = self.ws.work / "puff-mask.svg"
            mask_svg.write_bytes(svg_colors.paint_by_id(src.read_bytes(), self.puff_ids, "#ffffff", "#000000"))
            mask_project = str(self.ws.work / "puff-mask.inkstitch-cli.json")
            mask_png = self.ws.out / "puff-mask.png"
            self.cli.run("document open (puff mask)", ["document", "open", "--project", mask_project,
                                                       "--svg", str(mask_svg)])
            self.cli.run("preview realistic (puff mask)", [
                "preview", "realistic", "--project", mask_project, "--out", str(mask_png),
                "--dpi", "200", "--fabric-color", "#000000"])
            with Image.open(png) as im:
                size = im.size
            mask = mask_from_render(mask_png.read_bytes(), size)
            if mask is None:
                log.warning("puff mask size differs for %s; preview left unshaded", self.spec.job_id)
                return
            png.write_bytes(add_puff_relief(png.read_bytes(), mask, px_per_mm=200 / 25.4))
            self.puff_shaded = True
        except (DigitizeError, OSError, ValueError) as exc:
            log.warning("puff shading skipped for %s: %s", self.spec.job_id, exc)

    def _export_primary(self) -> Path:
        fmt = self.spec.output_format
        primary = self.ws.out / f"design.{fmt}"
        self._exported = self.cli.run("export file", ["export", "file", "--project", self.P,
                                                      "--format", fmt, "--out", str(primary)])
        return primary

    def verify_threads(self) -> None:
        """The last check: in the finished stitch file, no thread may join two objects.

        Everything before this plans by rule, and nothing looked at the result:
        a redrawn badge went out with thread running from letter to letter
        (Ruky, 2026-12-19). `stray_threads.find` reads the file the customer
        will get and lists every piece of thread lying in plain sight between
        objects. Each element one starts at is told to trim after itself, the
        file is written again and checked again. What is still there after
        STRAY_FIX_ROUNDS is recorded (`stray_threads` in the stitch metadata
        and the pipeline log). A check that cannot run never fails the order.
        """
        trimmed: set[str] = set()
        self.strays = None
        for attempt in range(STRAY_FIX_ROUNDS + 1):
            primary = self._export_primary()
            started = time.monotonic()
            try:
                shapes = stitched_shapes_mm(self.ws.work / "design.svg")
                runs = set(self._ids("running_stitch"))
                found, offset, colours = self._stray_threads(primary, shapes, runs)
            except Exception as exc:
                log.warning("stray thread check failed for %s: %s", self.spec.job_id, exc)
                self.cli.log.append({"step": "stray threads", "note": repr(exc)[:300]})
                return
            self.strays = found
            entry = {"step": "stray threads", "round": attempt, "found": len(found),
                     "threads": [s.as_dict() for s in found[:20]], "seconds": round(time.monotonic() - started, 2)}
            self.cli.log.append(entry)
            if not found or attempt == STRAY_FIX_ROUNDS:
                return
            ids = sorted(self._elements_at(found, shapes, offset, colours) - trimmed)
            entry["trim_after"] = ids
            if not ids:
                return   # nothing more a trim can do (a thread inside one shape)
            self.cli.run("params set (stray threads)", ["params", "set", "--project", self.P,
                                                        "--ids", ",".join(ids), "--trim-after", "true"])
            trimmed.update(ids)

    def _stray_threads(self, stitch_file: Path, shapes: dict[str, dict], runs: set[str]):
        """Stray threads in `stitch_file`, with what ties the file to the drawing:
        the offset from file to document coordinates (mm) and each colour block's thread."""
        blocks = stray_threads.read_blocks(stitch_file)
        points = [p for block in blocks for a, b, _ in block for p in (a, b)]
        if not shapes:
            raise ValueError("no shapes in the drawing to check the stitches against")
        # The file's coordinates start at the middle of the design; the drawing's at its top-left.
        boxes = [e["shape"].bounds for e in shapes.values()]
        drawn = ((min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2,
                 (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2)
        sewn = ((min(p[0] for p in points) + max(p[0] for p in points)) / 2,
                (min(p[1] for p in points) + max(p[1] for p in points)) / 2)
        offset = (drawn[0] - sewn[0], drawn[1] - sewn[1])
        # Lines that are meant to be lines: running-stitch elements, and any stroke drawn as
        # one line (a satin column has two rails; a single line sews along itself).
        meant = [[(x - offset[0], y - offset[1]) for x, y in line]
                 for element_id, e in shapes.items()
                 if element_id in runs or (e["line"] and len(e["points"]) == 1) for line in e["points"]]
        # Colour blocks follow the drawing's order: one block per run of shapes in one thread.
        colours: list[str] = []
        for e in shapes.values():
            if not colours or colours[-1] != e["colour"]:
                colours.append(e["colour"])
        if len(colours) != len(blocks):
            colours = []
        return stray_threads.find(stitch_file, meant), offset, colours

    def _elements_at(self, strays, shapes: dict[str, dict], offset, colours: list[str]) -> set[str]:
        """The elements a stray thread leaves from: the ones that should trim after themselves."""
        from shapely.geometry import Point

        ids: set[str] = set()
        for stray in strays:
            start = Point(stray.start[0] + offset[0], stray.start[1] + offset[1])
            colour = colours[stray.block] if stray.block < len(colours) else None
            near = sorted((e["shape"].distance(start), element_id) for element_id, e in shapes.items()
                          if colour is None or e["colour"] == colour)
            ids.update(element_id for distance, element_id in near[:3] if distance <= STRAY_NEAR_MM)
        return ids

    def export(self) -> tuple[Path, dict]:
        primary = self.ws.out / f"design.{self.spec.output_format}"
        if getattr(self, "_exported", None) is None or not primary.exists():
            primary = self._export_primary()
        exported = self._exported
        decoded = self.cli.run("validate decode", ["validate", "decode", str(primary)], check=False)
        return primary, {"export": exported, "decoded": decoded}

    def bundle(self) -> Path | None:
        """Every format in one zip, with a thread list. Made after the preview is
        published (run_digitize_job): nobody can download it before they have seen
        the preview and paid, and it costs another engine run (3 s here, more on
        the live worker) that the customer used to wait through."""
        bundle = self._export_zip(self.ws.out / "design-all-formats.zip")
        if bundle is None:
            return None
        try:
            self._add_thread_files(bundle)
        except (DigitizeError, OSError, zipfile.BadZipFile) as exc:   # the machine files still go out
            log.warning("worksheet or regular-thread files failed for %s: %s", self.spec.job_id, exc)
            self.cli.log.append({"step": "thread files", "note": repr(exc)[:300]})
        return bundle

    def _export_zip(self, out: Path) -> Path | None:
        try:
            self.cli.run("export zip", ["export", "zip", "--project", self.P,
                                        "--formats", ",".join(BUNDLE_FORMATS),
                                        "--threadlist", "--out", str(out)])
        except CliError as exc:
            log.warning("bundle export failed for %s: %s", self.spec.job_id, exc.detail)
            return None
        return out if out.exists() else None

    def _worksheet(self, name: str) -> Path | None:
        out = self.ws.out / name
        title = self.spec.text.text if self.spec.artwork is None and self.spec.text else self.spec.title
        payload = self.cli.run("export worksheet", [
            "export", "worksheet", "--project", self.P, "--out", str(out),
            "--format", self.spec.output_format, "--title", title], check=False)
        return out if out.exists() and not payload.get("error") else None

    def _add_thread_files(self, bundle: Path) -> None:
        """The worksheet (thread weight and needle size on top) and, when a colour
        needs 60 weight thread, the whole design again for a customer who only has
        40 weight: the same shapes with the spacing they had before the pick.
        Added to the zip, and kept in `extras` for their own download buttons.
        They go after the main files: the Design Studio opens the zip's first PES."""
        if self.thread is None:
            return
        added: list[tuple[str, bytes]] = []
        sheet = self._worksheet("worksheet.pdf")
        if sheet is not None:
            self.extras["worksheet"] = sheet
            added.append((sheet.name, sheet.read_bytes()))
        if self.needs_fine_thread:
            added += self._regular_thread_files()
        with zipfile.ZipFile(bundle, "a", zipfile.ZIP_DEFLATED) as z:
            for name, data in added:
                z.writestr(name, data)

    def _regular_thread_files(self) -> list[tuple[str, bytes]]:
        """[(name in the zip, contents)] of the design spaced for 40 weight thread.
        The job's last step, so nothing after it reads the changed spacing."""
        spaced = self.cli.run("document set-thread-weight (regular)", [
            "document", "set-thread-weight", str(REGULAR_WEIGHT), "--project", self.P], check=False)
        regular = self._export_zip(self.ws.out / "regular-thread.zip") if spaced.get("colors") else None
        if regular is None:
            return []
        with zipfile.ZipFile(regular) as z:
            files = [(name, z.read(name)) for name in z.namelist()]
        fmt = self.spec.output_format
        for name, data in files:
            if name.lower().endswith(f".{fmt}"):
                single = self.ws.out / f"design-40-weight.{fmt}"
                single.write_bytes(data)
                self.extras["regular_thread"] = single
        sheet = self._worksheet("worksheet-40-weight.pdf")
        if sheet is not None:
            files.append(("worksheet.pdf", sheet.read_bytes()))
        return [(f"{REGULAR_FOLDER}/{name}", data) for name, data in files]

    # -- orchestration -------------------------------------------------------
    def _stage(self, name: str) -> None:
        if self.on_stage is not None:
            self.on_stage(name)

    def run(self) -> DigitizeResult:
        self._stage("read")
        art_size = self.prepare_document()
        self.set_context()
        self._stage("stitches")
        self.assign_stitches()
        art_satins = self._ids("satin_column") if self.spec.puff and self.spec.artwork else []
        text_ids = self.add_text(art_size)
        self._stage("order")
        self.order_and_trim()
        self.overlap_colours()
        if self.spec.puff:
            self.apply_puff(text_ids, art_satins)
        self.pick_thread()             # after everything that sets spacing, before the checks
        self._stage("check")
        findings = self.check()
        self.verify_threads()          # before the preview: it may add trims
        self._stage("preview")
        png, stats = self.preview()
        self._stage("files")
        primary, exported = self.export()
        metadata = build_metadata(self.spec, stats, exported, findings)
        if self.thread is not None:
            metadata["thread"] = thread_summary(self.thread, metadata["color_stops"])
        if self.strays is not None:
            metadata["stray_threads"] = len(self.strays)
        if self.spec.text:
            metadata["lettering_findings"] = self.lettering
        if self.spec.puff:
            metadata["puff_shaded"] = self.puff_shaded
            metadata["puff_flat_parts"] = self.flat_parts
        return DigitizeResult(preview_png=png, stitch_file=primary, metadata=metadata,
                              warnings=self.warnings, digitizer=self)


def _size_after(payload: dict, fallback: tuple[float, float]) -> tuple[float, float]:
    after = (payload.get("size_mm") or {}).get("after")
    if isinstance(after, dict):
        w = after.get("width") or after.get("width_mm")
        h = after.get("height") or after.get("height_mm")
        if w and h:
            return float(w), float(h)
    if isinstance(after, (list, tuple)) and len(after) == 2:
        return float(after[0]), float(after[1])
    return fallback


def thread_summary(picked: dict, color_stops: list[dict]) -> dict:
    """What the site shows: the needle, and the weights in use. Also writes each colour
    stop's `weight` (40 for a colour the CLI didn't list, as its worksheet does)."""
    weights = {str(c).lower(): v.get("weight") for c, v in picked["colors"].items()}
    for stop in color_stops:
        stop["weight"] = weights.get(str(stop.get("color")).lower()) or REGULAR_WEIGHT
    return {"needle": picked["needle"], "weights": sorted({w for w in weights.values() if w})}


def build_metadata(spec: JobSpec, stats: dict, exported: dict, findings: list[dict]) -> dict:
    decoded = exported.get("decoded") or {}
    bbox = decoded.get("bounding_box") or {}
    stops = [{"index": c.get("index"), "color": c.get("rgb"), "stitches": c.get("stitches")}
             for c in stats.get("color_stops", []) if isinstance(c, dict)]
    return {
        "stitch_count": decoded.get("stitches") or stats.get("stitch_count"),
        "width_mm": bbox.get("width_mm") or spec.width_mm,
        "height_mm": bbox.get("height_mm") or spec.height_mm,
        "color_stops": stops,
        "color_changes": decoded.get("color_changes"),
        "stops": decoded.get("stops"),
        "trims": decoded.get("trims"),
        "estimated_time_seconds": stats.get("estimated_time_seconds"),
        "format": spec.output_format,
        "mode": spec.mode,
        "lint_findings": [{"severity": f.get("severity"), "check": f.get("check"),
                           "message": f.get("message")} for f in findings][:50],
    }


# ---------------------------------------------------------------------------
# Entry point for routers (BackgroundTasks)
# ---------------------------------------------------------------------------
def _seconds_since(iso: Any) -> float | None:
    """Seconds from a row's created_at (UTC ISO text) to now: how long the job waited
    for a worker (the queue, a worker starting up, upload copying)."""
    from datetime import datetime, timezone
    try:
        then = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - then).total_seconds(), 1)


def _timing(waited: float | None, started: float, preview_at: float | None = None) -> dict:
    """Last pipeline log entry: where a customer's wait went (the steps above carry their own
    seconds). `preview_seconds`: from the worker picking the job up to the preview going out."""
    now = round(time.monotonic() - started, 1)
    return {"step": "timing", "waited_for_worker_seconds": waited,
            "preview_seconds": now if preview_at is None else preview_at, "job_seconds": now}


# The stages of Digitizer.run, in order, as the customer's progress bar names them.
STAGES = ("read", "stitches", "order", "check", "preview", "files")


class ProgressReporter:
    """Writes the stage a job is on to its row as `progress`, so the site can show a bar that
    follows the real work: {"started_at", "stage", "stage_started_at", "done": [{"stage",
    "seconds"}], "finished_at"}. Times are this server's clock; GET /jobs/{id} sends
    `server_time` with them. A progress write that fails is only logged: it never costs the job."""

    def __init__(self, store: Store, job_id: str):
        self.store, self.job_id = store, job_id
        self.started_at = now_iso()
        self.done: list[dict] = []
        self.stage: str | None = None
        self._since = time.monotonic()

    def _write(self, extra: dict | None = None) -> None:
        try:
            self.store.update_job(self.job_id, {"progress": {
                "started_at": self.started_at, "stage": self.stage,
                "stage_started_at": now_iso(), "done": list(self.done), **(extra or {})}})
        except Exception:
            log.exception("progress write failed for %s", self.job_id)

    def _close(self) -> None:
        if self.stage is not None:
            self.done.append({"stage": self.stage, "seconds": round(time.monotonic() - self._since, 1)})

    def start(self, stage: str) -> None:
        if any(d["stage"] == stage for d in self.done) or stage == self.stage:
            self.done = []          # the job is being run again from the top
        else:
            self._close()
        self.stage, self._since = stage, time.monotonic()
        self._write()

    def finish(self) -> None:
        self._close()
        self.stage = None
        self._write({"finished_at": now_iso()})


def _slots(settings: Settings) -> threading.BoundedSemaphore:
    global _job_slots
    if _job_slots is None:
        _job_slots = threading.BoundedSemaphore(max(1, settings.max_concurrent_jobs))
    return _job_slots


def extra_key(job_id: str, kind: str, output_format: str) -> str:
    """Where a job's extra download lives in the private bucket (`extra_files` lists the ones it has)."""
    name = {"worksheet": "worksheet.pdf", "regular_thread": f"design-40-weight.{output_format}"}[kind]
    return f"{job_id}/{name}"


def run_digitize_job(job_id: str, *, store: Store | None = None, settings: Settings | None = None,
                     catalog: FontCatalog | None = None) -> None:
    """Digitize one job end to end. Never raises: failures are written to the row."""
    store = store or get_store()
    settings = settings or get_settings()
    catalog = catalog or font_catalog()
    ws = Workspace.for_job(settings.jobs_root, job_id)
    runner = CliRunner(settings.cli_bin, ws.work, settings.cli_timeout_seconds)

    with _slots(settings):
        started = time.monotonic()
        try:
            job = store.get_job(job_id)
            if job is None:
                return
            store.update_job(job_id, {"status": "processing", "error_message": None})
            waited = _seconds_since(job.get("created_at"))
            progress = ProgressReporter(store, job_id)
            spec = build_spec(job, ws, catalog, settings.fonts_dir)
            digitizer = Digitizer(spec, ws, runner, settings.inkscape_bin, settings, progress.start)
            try:
                result = digitizer.run()
            except DigitizeError as exc:
                if not digitizer.redraw_used:
                    raise
                # The AI redraw must never cost an order the plain trace could fill.
                # (Seen 2026-12-18: the engine found satin columns to puff in a traced
                # "F" but not in the model's cleaner drawing of the same letter.)
                runner.log.append({"step": "ai redraw", "used": False,
                                   "note": f"failed with the redraw, running again without it: "
                                           f"{(exc.detail or exc.customer_message)[:300]}"})
                ws.start_over()
                result = Digitizer(spec, ws, runner, settings.inkscape_bin, on_stage=progress.start).run()

            preview = watermark_png(result.preview_png.read_bytes(), f"PREVIEW · {settings.brand_name}")
            preview_key = f"{job_id}/preview.png"
            store.upload(PREVIEWS_BUCKET, preview_key, preview, "image/png")

            stitch_key = f"{job_id}/design.{spec.output_format}"
            store.upload(STITCH_BUCKET, stitch_key, result.stitch_file.read_bytes(),
                         "application/octet-stream")
            q = quote(pricing_table(), width_mm=spec.width_mm, height_mm=spec.height_mm,
                      mode=spec.mode, vectorize_upgrade=spec.vectorize_upgrade)
            progress.finish()
            store.update_job(job_id, {
                "status": "preview_ready",
                "stitch_metadata": {**result.metadata, "warnings": result.warnings, "bundle_pending": True},
                "preview_path": preview_key,
                "stitch_file_path": stitch_key,
                "stitch_bundle_path": None,
                "price_base_cents": q.base_cents,
                "price_puff_cents": q.puff_cents,
                "price_vectorize_cents": q.vectorize_cents,
                "price_total_cents": q.total_cents,
                "currency": q.currency,
                "pipeline_log": runner.log + [_timing(waited, started)],
            })
            preview_at = round(time.monotonic() - started, 1)
            # The preview is out; the all-formats zip follows (Digitizer.bundle). Download
            # answers "still being made" for the few seconds until its path is written.
            bundle_key, extras = None, []
            try:
                bundle = result.digitizer.bundle()
                if bundle is not None:
                    key = f"{job_id}/design-all-formats.zip"
                    store.upload(STITCH_BUCKET, key, bundle.read_bytes(), "application/zip")
                    bundle_key = key
                    for kind, path in result.digitizer.extras.items():
                        store.upload(STITCH_BUCKET, extra_key(job_id, kind, spec.output_format), path.read_bytes(),
                                     "application/pdf" if kind == "worksheet" else "application/octet-stream")
                        extras.append(kind)
            except Exception:  # the preview and the main file are out: never fail the order now
                log.exception("all-formats zip failed for %s", job_id)
            store.update_job(job_id, {
                "stitch_bundle_path": bundle_key,
                "stitch_metadata": {**result.metadata, "warnings": result.warnings, "extra_files": extras},
                "pipeline_log": runner.log + [_timing(waited, started, preview_at)]})
        except DigitizeError as exc:
            log.warning("job %s failed: %s", job_id, exc.detail or exc.customer_message)
            store.update_job(job_id, {"status": "failed", "error_message": exc.customer_message,
                                      "stitch_metadata": {"retry": exc.retry} if exc.retry else None,
                                      "pipeline_log": runner.log + [{"error": exc.detail[:2000]}]})
        except Exception as exc:  # unexpected: keep the customer message generic
            log.exception("job %s crashed", job_id)
            store.update_job(job_id, {"status": "failed",
                                      "error_message": "Something went wrong on our side. Please try again.",
                                      "pipeline_log": runner.log + [{"error": repr(exc)[:2000]}]})
        finally:
            if not settings.keep_workspaces:
                ws.remove()
