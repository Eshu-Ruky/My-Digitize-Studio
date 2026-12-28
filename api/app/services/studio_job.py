"""Designs saved from the Design Studio: their files, and the job that sews them with the engine.

The studio sends each design twice: as stitches it made itself (VP3) and as the design itself
(shapes, stitch types, settings). The upload route stores files made from the studio's stitches
straight away. When the design came too, `run_studio_job` then has Ink/Stitch sew it
(`document import-design`, cli-anything-inkstitch) and replaces those files with the engine's.
If that can't be done, or the result isn't the same design, the studio's own files stay: a save
never fails because of the engine.
"""
from __future__ import annotations

import io
import json
import logging
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Settings, get_settings
from ..store import STITCH_BUCKET, Store, get_store
from .digitizer import CliRunner, DigitizeError, _slots
from .hus_writer import write_hus
from .stitch_convert import (STUDIO_WRITE_FORMATS, Conversion, ConvertError, Design, _read, color_sheet, compare,
                             convert, read_design)

log = logging.getLogger(__name__)

FORMATS = STUDIO_WRITE_FORMATS + ("hus",)
HOOPING_NOTE = """

Hoopings: {n}. Sew them in number order. Each hooping starts with small
alignment crosses at its corners; line them up with the crosses already
sewn by the hooping before it, then sew the rest."""

# One design takes the engine from a few seconds to about two minutes. A long list of team names
# would keep the customer waiting for most of an hour, so those keep the studio's stitches.
MAX_ENGINE_PARTS = 20
ENGINE_BUDGET_SECONDS = 15 * 60
# The engine places the edge of a satin or fill slightly differently; more than this is another design.
SIZE_TOLERANCE_MM = 2.0
SIZE_TOLERANCE_SHARE = 0.06


@dataclass
class Part:
    """One machine file in every format: the design, one of its hoopings, or it with one team name."""
    files: dict[str, bytes]
    conversions: dict[str, Conversion]

    @property
    def source(self) -> Design:
        return self.conversions["pes"].source


@dataclass
class Order:
    stem: str
    output_format: str
    brand: str
    design: Part
    hoopings: list[Part] = field(default_factory=list)
    names: list[tuple[str, Part]] = field(default_factory=list)   # file name part, files

    def parts(self) -> list[Part]:
        """The design first, then its hoopings or names: the order the projects are kept in."""
        return [self.design, *self.hoopings, *(p for _, p in self.names)]


def make_part(data: bytes, file_name: str, brand: str) -> Part:
    """Every format from one stitch file; convert() reads each result back and checks it."""
    files, conversions = {}, {}
    for fmt in STUDIO_WRITE_FORMATS:
        conversions[fmt] = convert(data, file_name, fmt, brand=brand, targets=STUDIO_WRITE_FORMATS)
        files[fmt] = conversions[fmt].data
    hus = _hus(data, file_name, conversions["pes"].source)
    if hus:
        files["hus"] = hus
    return Part(files, conversions)


def _hus(data: bytes, file_name: str, source: Design) -> bytes | None:
    """The same stitches as a HUS file, read back and checked; None if it would not be the same."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"source{Path(file_name).suffix}"
        src.write_bytes(data)
        out = Path(tmp) / "result.hus"
        try:
            data = write_hus(_read(src))
            out.write_bytes(data)
            check = compare(source, read_design(out))
        except Exception:  # noqa: BLE001
            log.exception("could not write a HUS file")
            return None
    return data if check["ok"] else None


def store_files(store: Store, job_id: str, order: Order) -> dict:
    """Upload the file to sew and the all-formats zip; returns their job fields."""
    stem, fmt = order.stem, order.output_format
    sheet = _sheet(order)
    if order.hoopings:
        # the file to sew is the set of hoopings in the chosen format
        n = len(order.hoopings)
        stitch_key = f"{job_id}/{stem}-{n}-hoopings-{fmt}.zip"
        blob = _zip({f"{stem}-hooping-{i + 1}-of-{n}.{fmt}": p.files[fmt] for i, p in enumerate(order.hoopings)}
                    | {f"{stem}-threads.txt": sheet})
    elif order.names:
        stitch_key = f"{job_id}/{stem}-{len(order.names)}-names-{fmt}.zip"
        blob = _zip({f"{stem}-{slug}.{fmt}": p.files[fmt] for slug, p in order.names}
                    | {f"{stem}-threads.txt": sheet})
    else:
        stitch_key, blob = f"{job_id}/{stem}.{fmt}", order.design.files[fmt]
    store.upload(STITCH_BUCKET, stitch_key, blob,
                 "application/zip" if stitch_key.endswith(".zip") else "application/octet-stream")

    everything: dict[str, bytes | str] = {f"{stem}.{f}": b for f, b in order.design.files.items()}
    for i, p in enumerate(order.hoopings):
        everything |= {f"hoopings/{stem}-hooping-{i + 1}-of-{len(order.hoopings)}.{f}": b for f, b in p.files.items()}
    for slug, p in order.names:
        everything |= {f"names/{stem}-{slug}.{f}": b for f, b in p.files.items()}
    bundle_key = f"{job_id}/{stem}-all-formats.zip"
    store.upload(STITCH_BUCKET, bundle_key, _zip(everything | {f"{stem}-threads.txt": sheet}), "application/zip")
    return {"stitch_file_path": stitch_key, "stitch_bundle_path": bundle_key}


def _zip(entries: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def _sheet(order: Order) -> str:
    source = order.design.source
    if order.output_format == "hus":
        sheet = color_sheet(order.brand, f"{order.stem}.vp3", f"{order.stem}.hus", source, source)
    else:
        sheet = order.design.conversions[order.output_format].sheet
    return sheet + (HOOPING_NOTE.format(n=len(order.hoopings)) if order.hoopings else "")


def metadata(order: Order, sewn_by: str, team_names: list[str]) -> dict:
    source = order.design.source
    width_mm, height_mm = (round(v, 2) for v in source.size_mm)
    colors = source.colors or order.design.conversions["pes"].preview_colors
    return {
        "source": "studio",
        "sewn_by": sewn_by,  # "engine" (Ink/Stitch) or "studio" (the browser's own stitches)
        "stitch_count": len(source.points),
        "width_mm": width_mm,
        "height_mm": height_mm,
        "color_stops": [{"index": i, "color": colors[i] if i < len(colors) else None, "stitches": n}
                        for i, n in enumerate(source.block_stitches())],
        "color_changes": max(0, source.blocks - 1),
        "trims": source.trims,
        "format": order.output_format,
        "hoopings": len(order.hoopings),
        "names": team_names if order.names else [],
        "mode": "standard",
        "lint_findings": [],
        "warnings": [],
    }


# ---------------------------------------------------------------------------
# The engine job
# ---------------------------------------------------------------------------
class NotTheSame(Exception):
    """The engine's result is not the design the customer saved."""


def _prefix(job_id: str) -> str:
    return f"inputs/{job_id}/studio/"


def keep_for_engine(store: Store, job_id: str, order: Order, projects: list[bytes], team_names: list[str]) -> None:
    """Put the designs where the job finds them, one per Order.parts() entry."""
    for i, project in enumerate(projects):
        store.upload(STITCH_BUCKET, f"{_prefix(job_id)}{i}.tatami.json", project, "application/json")
    store.upload(STITCH_BUCKET, _prefix(job_id) + "order.json", json.dumps({
        "stem": order.stem, "hoopings": len(order.hoopings), "slugs": [slug for slug, _ in order.names],
        "names": team_names,
        "parts": [{"size_mm": list(p.source.size_mm), "colors": sorted(set(p.source.colors or []))}
                  for p in order.parts()],
    }).encode(), "application/json")


def _check_same(source: Design, asked: dict) -> None:
    for got, want in zip(source.size_mm, asked["size_mm"]):
        if abs(got - want) > max(SIZE_TOLERANCE_MM, SIZE_TOLERANCE_SHARE * want):
            raise NotTheSame(f"size {source.size_mm}, asked {asked['size_mm']}")
    if asked["colors"] and sorted(set(source.colors or [])) != asked["colors"]:
        raise NotTheSame(f"colors {source.colors}, asked {asked['colors']}")


def sew(cli: CliRunner, work: Path, name: str, project: bytes) -> bytes:
    """One design sewn by the engine, as VP3 (it keeps the real thread colors)."""
    design, doc, out = work / f"{name}.tatami.json", str(work / f"{name}.inkstitch-cli.json"), work / f"{name}.vp3"
    design.write_bytes(project)
    cli.run("document import-design", ["document", "import-design", "--project", doc, "--design", str(design),
                                       "--svg-out", str(work / f"{name}.svg")])
    cli.run("export file", ["export", "file", "--project", doc, "--format", "vp3", "--out", str(out)])
    return out.read_bytes()


def run_studio_job(job_id: str, *, store: Store | None = None, settings: Settings | None = None) -> str:
    """Sew a saved design with the engine. Never raises, and always leaves the job ready:
    at worst with the studio's own files. Returns the job's status."""
    store = store or get_store()
    settings = settings or get_settings()
    job = store.get_job(job_id)
    if job is None:
        return "missing"
    if job["status"] not in ("queued", "processing"):
        return job["status"]  # a repeated task

    work = Path(settings.jobs_root).resolve() / f"studio-{job_id}"
    cli = CliRunner(settings.cli_bin, work, settings.cli_timeout_seconds)
    done: dict = {}
    with _slots(settings):
        try:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            store.update_job(job_id, {"status": "processing"})
            asked = json.loads(store.download(STITCH_BUCKET, _prefix(job_id) + "order.json"))
            stem, slugs, hoopings = asked["stem"], asked["slugs"], asked["hoopings"]
            names = [stem, *(f"{stem}-hooping-{i + 1}" for i in range(hoopings)), *(f"{stem}-{s}" for s in slugs)]
            until = time.monotonic() + ENGINE_BUDGET_SECONDS
            parts = []
            for i, (name, want) in enumerate(zip(names, asked["parts"])):
                if time.monotonic() > until:
                    raise NotTheSame(f"out of time after {i} of {len(names)}")
                project = store.download(STITCH_BUCKET, f"{_prefix(job_id)}{i}.tatami.json")
                part = make_part(sew(cli, work, f"part-{i}", project), f"{name}.vp3", settings.brand_name)
                _check_same(part.source, want)
                if job["output_format"] not in part.files:
                    raise NotTheSame(f"no {job['output_format']} file")
                parts.append(part)
            order = Order(stem, job["output_format"], settings.brand_name, parts[0], parts[1:1 + hoopings],
                          list(zip(slugs, parts[1 + hoopings:])))
            meta = metadata(order, "engine", asked["names"])
            done = {**store_files(store, job_id, order), "stitch_metadata": meta}
        except (DigitizeError, ConvertError, NotTheSame) as exc:
            detail = getattr(exc, "detail", "") or str(exc)
            log.warning("studio design %s keeps the studio's stitches: %s", job_id, detail)
            cli.log.append({"step": "sew with the engine", "used": False, "note": detail[:2000]})
        except Exception as exc:  # noqa: BLE001
            log.exception("studio design %s keeps the studio's stitches", job_id)
            cli.log.append({"step": "sew with the engine", "used": False, "note": repr(exc)[:2000]})
        finally:
            if not settings.keep_workspaces:
                shutil.rmtree(work, ignore_errors=True)
        store.update_job(job_id, {"status": "preview_ready", "pipeline_log": cli.log, **done})
    return "preview_ready"
