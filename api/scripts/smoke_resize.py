"""Resize the sample stitch files with the real CLI and Ink/Stitch.

Inside the API image (from the repository root):

    docker run --rm -v "$PWD/api/scripts:/scripts:ro" -v "$PWD/api/tests/stitch_files:/stitch:ro" \
        -v /tmp/smoke:/out digitize-api python /scripts/smoke_resize.py

Each case writes the resized file and the before / after stitch drawings to
/out/resize-<case>/ and one line here. The exit code is 1 when a file that
should be re-stitched was not (the engine no longer rebuilds it, or a check
failed), so a new engine version cannot quietly turn the resizer into plain
scaling. The wolf is here to be read, not to fail the run: today the engine
reads one of its colours 17 % too dense, so it is refused past 10 %; when an
engine version rebuilds it, the line says so and CASES can expect it.
"""
import json, os, shutil, sys, time
from pathlib import Path

sys.path.insert(0, os.environ.get("API_ROOT", "/srv/api"))
from app.config import get_settings
from app.services import stitch_resize
from app.services.digitizer import CliRunner
from app.services.stitch_convert import ConvertError

STITCH = Path(os.environ.get("STITCH_FILES", "/stitch"))
OUT = Path(os.environ.get("SMOKE_OUT", "/out"))
# case: file, target, scale, expected outcome
CASES = {
    "lettering_150": ("lettering.pes", "pes", 1.5, "restitched"),
    "badge_150": ("badge.pes", "pes", 1.5, "restitched"),
    "badge_60": ("badge.pes", "dst", 0.6, "restitched"),
    "logo_200": ("logo.jef", "jef", 2.0, "restitched"),
    "logo_50": ("logo.vp3", "exp", 0.5, "restitched"),
    "wolf_150": ("wolf.dst", "dst", 1.5, "limited"),
    "wolf_108": ("wolf.dst", "pes", 1.08, "scaled"),
}
settings = get_settings()
failed = 0
for name in sys.argv[1:] or list(CASES):
    file, target, scale, expected = CASES[name]
    out = OUT / f"resize-{name}"
    work = out / "work"
    shutil.rmtree(out, ignore_errors=True)
    work.mkdir(parents=True)
    cli = CliRunner(settings.cli_bin, work, settings.cli_timeout_seconds)
    started = time.time()
    try:
        done = stitch_resize.resize((STITCH / file).read_bytes(), file, target, scale, work=work, cli=cli,
                                    brand=settings.brand_name)
        outcome = done.method
        (out / done.filename).write_bytes(done.data)
        (out / "before.png").write_bytes(done.before_png)
        (out / "after.png").write_bytes(done.after_png)
        detail = (f"{len(done.source.points):,} -> {len(done.result.points):,} stitches, "
                  f"{done.result.size_mm[0]:.1f} x {done.result.size_mm[1]:.1f} mm, "
                  f"outline {done.check['outline_within']}, thread x{done.check['thread_ratio']}"
                  + (f"  ({done.why_scaled})" if done.why_scaled else ""))
        json.dump({"outcome": outcome, "check": done.check, "found": done.found, "spacing": done.spacing,
                   "why_scaled": done.why_scaled, "steps": done.steps}, open(out / "resize.json", "w"), indent=1)
    except stitch_resize.ResizeLimited as exc:
        outcome, detail = "limited", exc.why
    except ConvertError as exc:
        outcome, detail = "failed", str(exc)
    ok = outcome == expected
    failed += expected == "restitched" and not ok
    print(f"{name}: {outcome}{'' if ok else f' (expected {expected})'} in {time.time() - started:.0f}s  {detail}",
          flush=True)
sys.exit(1 if failed else 0)
