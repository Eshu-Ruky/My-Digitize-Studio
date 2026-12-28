"""Sew designs saved from the Design Studio with the real CLI and Ink/Stitch.

Inside the API image (from the repository root), with a folder of saved designs, each a folder
holding design.tatami.json and design.vp3 (the CLI's editor/scripts/site-check.mjs writes one):

    docker run --rm -v "$PWD/api/scripts:/scripts:ro" -v /tmp/saved:/saved:ro \
        -v /tmp/smoke:/out digitize-api python /scripts/smoke_studio.py

The exit code is 1 when a design comes back as another design, or not at all: customers would then
get the studio's own stitches instead of the engine's.
"""
import json, os, sys, time
from pathlib import Path

sys.path.insert(0, os.environ.get("API_ROOT", "/srv/api"))
from app.config import get_settings
from app.services.digitizer import CliRunner
from app.services.stitch_convert import draw_preview
from app.services.studio_job import _check_same, make_part, sew

SAVED = Path(os.environ.get("SAVED_DESIGNS", "/saved"))
OUT = Path(os.environ.get("SMOKE_OUT", "/out"))
settings = get_settings()
folders = sorted(p.parent for p in SAVED.rglob("design.tatami.json"))
failed = not folders
for folder in folders:
    name = folder.name if folder != SAVED else "design"
    work = OUT / f"studio-{name}"
    work.mkdir(parents=True, exist_ok=True)
    cli = CliRunner(settings.cli_bin, work, settings.cli_timeout_seconds)
    started = time.time()
    try:
        studio = make_part((folder / "design.vp3").read_bytes(), "design.vp3", settings.brand_name)
        engine = make_part(sew(cli, work, "sewn", (folder / "design.tatami.json").read_bytes()), "design.vp3",
                           settings.brand_name)
        src = studio.source
        _check_same(engine.source, {"size_mm": list(src.size_mm), "colors": sorted(set(src.colors or []))})
        (work / "engine.png").write_bytes(draw_preview(engine.source, engine.source.colors))
        print(f"{name}: sewn in {time.time() - started:.0f}s, {len(engine.source.points):,} stitches "
              f"(studio {len(src.points):,}), formats {' '.join(sorted(engine.files))}", flush=True)
    except Exception as exc:  # noqa: BLE001
        failed = True
        print(f"{name}: FAILED: {getattr(exc, 'detail', '') or exc!r}", flush=True)
    (work / "steps.json").write_text(json.dumps(cli.log, indent=1))
sys.exit(1 if failed else 0)
