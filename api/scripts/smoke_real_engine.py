"""Run sample jobs through the real CLI, Ink/Stitch and Inkscape, no Supabase.

Inside the API image (from the repository root):

    docker run --rm -v "$PWD/api/scripts:/scripts:ro" -v /tmp/smoke:/out digitize-api \
        python /scripts/smoke_real_engine.py [case ...]

Each case writes the watermarked preview, the stitch files, the job row and
the job workspace to /out/<case>/. Look at the previews; read the lint
findings in job.json.
"""
import json, os, shutil, sys, time
os.environ.setdefault("JOBS_ROOT", "/tmp/jobs")
os.environ["KEEP_WORKSPACES"] = "true"
sys.path.insert(0, os.environ.get("API_DIR", "/srv/api"))
SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
OUT = os.environ.get("SMOKE_OUT", "/out")
from app.store import MemoryStore, set_store
from app.services import ai_vectorizer
from app.services.digitizer import run_digitize_job, Workspace
from app.config import get_settings

CASES = {
  "std_svg": dict(mode="standard", fmt="dst", w=100, h=60, art="logo.svg", colors={"#c8102e": "#2f6b3a"}),
  "puff_svg": dict(mode="3d_puff", fmt="dst", w=100, h=50, art="puff.svg"),
  "std_png": dict(mode="standard", fmt="pes", w=100, h=50, art="logo.png"),
  "puff_png_upgrade": dict(mode="3d_puff", fmt="dst", w=100, h=50, art="logo.png", vec=True),
  "text_only": dict(mode="standard", fmt="jef", w=110, h=30, text={"text": "Amelia", "font_id": "lobster", "font_source": "builtin", "height_mm": 18, "color": "#9b2226"}),
  "puff_text": dict(mode="3d_puff", fmt="dst", w=110, h=40, text={"text": "ACE", "font_id": "archivo-black", "font_source": "builtin", "height_mm": 20, "color": "#1f3a5f"}),
  # White parts (#F8FAFC): the preview and thread list must keep them white (not pale blue).
  "wolf": dict(mode="standard", fmt="dst", w=100, h=105, art="wolf.svg"),
  # Flat artwork with a dark silhouette at the back: the rim must sew as a satin
  # border after the shapes on it, and the fills must not all run one way.
  "bear": dict(mode="standard", fmt="dst", w=95, h=90, art="bear.svg"),
  "crest": dict(mode="standard", fmt="dst", w=85, h=100, art="crest.svg"),
  "std_svg_text": dict(mode="standard", fmt="dst", w=100, h=90, art="logo.svg", text={"text": "SMITH", "font_id": "anton", "font_source": "builtin", "height_mm": 15}),
  # 4.5 mm lettering: that thread is picked as 60 weight, so the job also makes the 40 weight copies.
  "small_text": dict(mode="standard", fmt="dst", w=100, h=70, art="logo.svg", text={"text": "EST 1998", "font_id": "archivo-black", "font_source": "builtin", "height_mm": 4.5, "color": "#1f3a5f"}),
  # The AI redraw without its GPU: the model's answer is a saved SVG. The CLI cleans it, checks
  # it against the picture (`artwork redraw`) and thickens the small lettering (`tools thicken`).
  "redraw": dict(mode="standard", fmt="dst", w=45, h=45, art="redraw.jpg", vec=True, redraw="redraw.svg"),
}
only = sys.argv[1:] or list(CASES)
s = MemoryStore(); set_store(s)
settings = get_settings()
for name in only:
    c = CASES[name]
    row = s.insert_job({"session_token": "guest-0123456789abcdef", "mode": c["mode"], "output_format": c["fmt"],
        "target_width_mm": c["w"], "target_height_mm": c["h"], "artwork_filename": c.get("art"),
        "artwork_kind": None if not c.get("art") else ("raster" if c["art"].endswith((".png", ".jpg")) else "vector"),
        "color_overrides": c.get("colors", {}), "text_params": c.get("text"), "vectorize_upgrade": c.get("vec", False)})
    ws = Workspace.for_job(settings.jobs_root, row["id"])
    if c.get("art"):
        shutil.copy(os.path.join(SAMPLES, c["art"]), ws.input / ("artwork" + os.path.splitext(c["art"])[1]))
    settings.vectorizer_url = "http://saved-answer" if c.get("redraw") else ""
    if c.get("redraw"):
        answer = open(os.path.join(SAMPLES, c["redraw"]), encoding="utf-8").read()
        ai_vectorizer.redraw = lambda image, settings, answer=answer: {"svg": answer}
    t = time.time()
    run_digitize_job(row["id"])
    job = s.get_job(row["id"])
    if c.get("redraw") and job["status"] == "preview_ready":
        tries = [e for e in job["pipeline_log"] if e.get("step") == "ai redraw"]
        if len(tries) != 1 or not tries[0]["used"]:
            job["status"], job["error_message"] = "failed", f"the redraw was not used: {tries}"
    od = os.path.join(OUT, name); os.makedirs(od, exist_ok=True)
    for (b, p), (data, ct) in s.objects.items():
        if p.startswith(row["id"]):
            open(f"{od}/{b}-{os.path.basename(p)}", "wb").write(data)
    json.dump({k: job.get(k) for k in ("status", "error_message", "stitch_metadata", "pipeline_log", "price_total_cents")},
              open(f"{od}/job.json", "w"), indent=1, default=str)
    if os.path.isdir(ws.root):
        shutil.copytree(ws.root, f"{od}/ws", dirs_exist_ok=True)
    print(f"{name}: {job['status']} in {time.time()-t:.0f}s  {job.get('error_message') or ''}", flush=True)
