"""Run a stitch-file resize from the free tools page.

There is no database row for a tool file. Everything about one resize lives in
the private bucket under tools/<id>/:

    source.<ext>   the upload
    meta.json      status (queued, working, ready, limited, failed), what was
                   asked for and, for staff, the engine's steps
    result.json    what the page shows when it is ready (figures, the two
                   stitch drawings)
    <name>.<ext>, <name>-colors.txt   the resized file and its color sheet

The upload route writes the first two and queues the job; the job (in this
process, or on the worker through Cloud Tasks) writes the rest.
"""
from __future__ import annotations

import base64
import json
import logging
import shutil
from pathlib import Path

from ..config import Settings, get_settings
from ..store import STITCH_BUCKET, Store, get_store, now_iso
from . import stitch_resize
from .digitizer import CliRunner, _slots
from .stitch_convert import ConvertError

log = logging.getLogger(__name__)

DONE = ("ready", "limited", "failed")


def prefix(file_id: str) -> str:
    return f"tools/{file_id}/"


def read_meta(store: Store, file_id: str) -> dict | None:
    try:
        return json.loads(store.download(STITCH_BUCKET, prefix(file_id) + "meta.json"))
    except Exception:  # noqa: BLE001  no such object, or not one of ours
        return None


def write_meta(store: Store, file_id: str, meta: dict) -> None:
    store.upload(STITCH_BUCKET, prefix(file_id) + "meta.json", json.dumps(meta).encode(), "application/json")


def _data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _figures(design, thread_mm: float) -> dict:
    return {**design.summary(), "thread_m": round(thread_mm / 1000, 2)}


def run_resize_job(file_id: str, *, store: Store | None = None, settings: Settings | None = None) -> str:
    """Resize one upload. Never raises: the outcome is written to meta.json.
    Returns the status."""
    store = store or get_store()
    settings = settings or get_settings()
    meta = read_meta(store, file_id)
    if meta is None or meta.get("tool") != "resize":
        return "missing"
    if meta.get("status") in DONE:
        return meta["status"]  # a repeated task

    work = Path(settings.jobs_root) / f"tool-{file_id}"
    cli = CliRunner(settings.cli_bin, work, settings.cli_timeout_seconds)
    with _slots(settings):
        try:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            write_meta(store, file_id, {**meta, "status": "working", "started_at": now_iso()})
            name = meta["source_name"]
            data = store.download(STITCH_BUCKET, prefix(file_id) + meta["source_key"])
            done = stitch_resize.resize(data, name, meta["target"], meta["scale"], work=work, cli=cli,
                                        brand=settings.brand_name)

            sheet_name = done.filename.rsplit(".", 1)[0] + "-colors.txt"
            store.upload(STITCH_BUCKET, prefix(file_id) + done.filename, done.data, "application/octet-stream")
            store.upload(STITCH_BUCKET, prefix(file_id) + sheet_name, done.sheet.encode(),
                         "text/plain; charset=utf-8")
            result = {
                "method": done.method,
                "scale": done.scale,
                "filename": done.filename,
                "sheet_filename": sheet_name,
                "source": {"filename": name, **_figures(done.source, stitch_resize.thread_mm(done.source))},
                "result": _figures(done.result, stitch_resize.thread_mm(done.result)),
                "check": {"ok": True, "outline_within": done.check["outline_within"]},
                "found": done.found,
                "spacing": done.spacing,
                "notes": done.notes,
                "preview_colors": done.preview_colors,
                "before": _data_url(done.before_png),
                "after": _data_url(done.after_png),
            }
            store.upload(STITCH_BUCKET, prefix(file_id) + "result.json", json.dumps(result).encode(),
                         "application/json")
            meta = {**meta, "status": "ready", "filename": done.filename, "sheet": sheet_name,
                    "method": done.method, "why_scaled": done.why_scaled, "check": done.check,
                    "steps": done.steps}
        except stitch_resize.ResizeLimited as exc:
            meta = {**meta, "status": "limited", "message": str(exc), "why": exc.why,
                    "min_scale": exc.min_scale, "max_scale": exc.max_scale, "steps": cli.log}
        except ConvertError as exc:
            meta = {**meta, "status": "failed", "message": str(exc), "steps": cli.log}
        except Exception as exc:  # unexpected: keep the customer message generic
            log.exception("resize %s crashed", file_id)
            meta = {**meta, "status": "failed", "error": repr(exc)[:2000], "steps": cli.log,
                    "message": "Something went wrong on our side. Please try again."}
        finally:
            if not settings.keep_workspaces:
                shutil.rmtree(work, ignore_errors=True)
        meta["finished_at"] = now_iso()
        try:
            write_meta(store, file_id, meta)
        except Exception:  # noqa: BLE001
            log.exception("resize %s: could not save its outcome", file_id)
            return "failed"
    return meta["status"]
