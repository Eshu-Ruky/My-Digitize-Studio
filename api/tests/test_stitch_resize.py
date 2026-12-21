"""The resizer: a stitch file in, the same design at a new size out.

The stitch engine is the stand-in (tests/fake_cli.py): its `export file` sews
the uploaded file back at the size `document resize` set, so everything
around the engine is tested for real, on the real stitch files in
tests/stitch_files/: reading, the two gates, the fallback to plain scaling,
the job, the routes. The engine itself is run by api/scripts/smoke_resize.py.
"""
import json
import os
import stat
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyembroidery
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app import config
from app.main import app
from app.routers import internal, tools
from app.services import job_queue, stitch_convert as sc, stitch_resize as sr
from app.services.digitizer import CliRunner
from app.services.tool_jobs import read_meta, run_resize_job, write_meta
from app.store import STITCH_BUCKET

HERE = Path(__file__).parent
FILES = HERE / "stitch_files"


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """The stand-in engine, run by the interpreter the tests run in (it needs
    pyembroidery), whatever `python3` is on PATH."""
    script = tmp_path / "engine"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "fake_cli.py"}" "$@"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("CLI_BIN", str(script))
    config.get_settings.cache_clear()
    return str(script)


def run(engine, tmp_path, name, target, scale):
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    return sr.resize((FILES / name).read_bytes(), name, target, scale, work=work,
                     cli=CliRunner(engine, work, 60), brand="TEST")


def moved(design, block, dx):
    """A copy with one colour block moved sideways."""
    points = [(x + dx, y) if b == block else (x, y) for (x, y), b in zip(design.points, design.block_of)]
    return sc.Design(fmt=design.fmt, points=points, block_of=list(design.block_of), cuts=set(design.cuts),
                     stops=set(design.stops), moves=set(design.moves), colors=design.colors)


# ---------------------------------------------------------------------------
# The measurement is pinned by controls: a file against itself, against itself
# moved, against a colour of it moved, against itself enlarged.
# ---------------------------------------------------------------------------
def test_a_file_measures_the_same_as_itself():
    badge = sc.read_design(FILES / "badge.pes")
    m = sr.measure(badge, badge)
    assert m["outline_within"] == 1.0 and m["thread_ratio"] == 1.0 and m["same_colors"]
    assert [b["thread_ratio"] for b in m["blocks"]] == [1.0, 1.0]


def test_the_whole_design_moved_is_still_the_same_design():
    """Formats place their origin differently, so position on the fabric is not compared."""
    badge = sc.read_design(FILES / "badge.pes")
    everything = sc.Design(fmt="pes", points=[(x + 30, y - 12) for x, y in badge.points],
                           block_of=badge.block_of, cuts=badge.cuts, stops=badge.stops, moves=badge.moves)
    assert sr.measure(badge, everything)["outline_within"] == 1.0


def test_one_color_moved_is_caught():
    badge = sc.read_design(FILES / "badge.pes")
    m = sr.measure(badge, moved(badge, 1, 1.5))
    assert m["blocks"][1]["outline_within"] < 0.8, m
    ok, why = sr.rebuild_gate(m)
    assert not ok and "outline" in why


def test_a_small_move_is_inside_the_tolerance():
    badge = sc.read_design(FILES / "badge.pes")
    assert sr.measure(badge, moved(badge, 1, 0.3))["outline_within"] >= sr.GATE_OUTLINE


def test_an_enlarged_copy_matches_at_its_scale_and_not_at_another():
    logo = sc.read_design(FILES / "logo.jef")
    bigger = sc.Design(fmt="jef", points=[(x * 1.5, y * 1.5) for x, y in logo.points],
                       block_of=logo.block_of, cuts=logo.cuts, stops=logo.stops, moves=logo.moves)
    at_scale = sr.measure(logo, bigger, 1.5)
    assert at_scale["outline_within"] == 1.0 and at_scale["thread_ratio"] == pytest.approx(1.5, abs=0.01)
    assert sr.measure(logo, bigger, 1.0)["outline_within"] < 0.5


def test_a_jump_is_not_thread():
    """The wolf jumps between shapes; a jump sews nothing and must not count as outline or thread."""
    wolf = sc.read_design(FILES / "wolf.dst")
    assert len(wolf.moves) >= 6
    longest = max(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
                  for runs in sr.sewn_runs(wolf) for run in runs for a, b in zip(run, run[1:]))
    assert longest < 8  # no sewn stretch is a 14 mm jump


def test_a_missing_color_is_caught():
    wolf = sc.read_design(FILES / "wolf.dst")
    keep = [i for i, b in enumerate(wolf.block_of) if b < 4]
    fewer = sc.Design(fmt="dst", points=[wolf.points[i] for i in keep], block_of=[wolf.block_of[i] for i in keep])
    m = sr.measure(wolf, fewer)
    assert not m["same_colors"]
    assert not sr.rebuild_gate(m)[0] and not sr.final_gate(m, 1.0)[0]


# ---------------------------------------------------------------------------
# The gates
# ---------------------------------------------------------------------------
def block(outline=1.0, ratio=1.0, thread=5000.0):
    return {"block": 1, "outline_within": outline, "thread_mm": thread, "thread_ratio": ratio}


def at_size(*blocks, ratio=1.0):
    return {"blocks": list(blocks), "thread_ratio": ratio, "same_colors": True,
            "outline_within": min(b["outline_within"] for b in blocks)}


def test_rebuild_gate():
    assert sr.rebuild_gate(at_size(block(0.98, 1.08)))[0]
    assert not sr.rebuild_gate(at_size(block(0.96, 1.0)))[0]            # outline off
    assert not sr.rebuild_gate(at_size(block(1.0, 1.2)))[0]             # a colour sewn 20 % too dense
    assert not sr.rebuild_gate(at_size(block(1.0, 0.85)))[0]            # or too thin
    assert not sr.rebuild_gate(at_size(block(), ratio=1.15))[0]         # the whole design
    # a short run of one colour is judged with the whole design, not alone
    assert sr.rebuild_gate(at_size(block(), block(1.0, 1.3, thread=60.0)))[0]


def test_final_gate_follows_the_scale():
    good = {"same_colors": True, "outline_within": 0.99}
    assert sr.final_gate({**good, "thread_ratio": 2.2}, 1.5)[0]         # fills: thread grows with the area
    assert sr.final_gate({**good, "thread_ratio": 1.5}, 1.5)[0]         # running stitch: with the length
    assert not sr.final_gate({**good, "thread_ratio": 1.0}, 1.5)[0]     # enlarged with no more thread
    assert not sr.final_gate({**good, "thread_ratio": 3.2}, 1.5)[0]
    assert sr.final_gate({**good, "thread_ratio": 0.3}, 0.5)[0]
    assert not sr.final_gate({**good, "thread_ratio": 0.8}, 0.5)[0]     # halved with the thread piled up
    assert not sr.final_gate({**good, "outline_within": 0.9, "thread_ratio": 2.2}, 1.5)[0]


# ---------------------------------------------------------------------------
# The two corrections made around the engine
# ---------------------------------------------------------------------------
def test_an_underlay_angle_written_twice_is_kept_once(tmp_path):
    svg = tmp_path / "d.svg"
    svg.write_text('<svg><path id="a" inkstitch:fill_underlay_angle="90 90 90"/>'
                   '<path id="b" inkstitch:fill_underlay_angle="45 -45"/>'
                   '<path id="c" inkstitch:fill_underlay_angle="90"/></svg>')
    assert sr.single_underlay_angles(svg) == 1
    text = svg.read_text()
    assert 'id="a" inkstitch:fill_underlay_angle="90"' in text
    assert 'id="b" inkstitch:fill_underlay_angle="45 -45"' in text   # a real cross-hatch stays
    assert sr.single_underlay_angles(svg) == 0


def test_carried_jumps_get_a_cut_and_nothing_else_changes(tmp_path):
    out = tmp_path / "engine-input.dst"
    assert sr.cut_carried_jumps(FILES / "wolf.dst", out) == 6
    wolf, copy = sc.read_design(FILES / "wolf.dst"), sc.read_design(out)
    same = sc.compare(wolf, copy)
    assert same["same_stitches"] and same["same_positions"] and same["same_color_stops"] and same["cuts_kept"]
    assert len(copy.cuts) == len(wolf.cuts) + 6


def test_a_file_that_already_cuts_is_left_alone(tmp_path):
    out = tmp_path / "engine-input.pes"
    assert sr.cut_carried_jumps(FILES / "lettering.pes", out) == 0
    assert not out.exists()


# ---------------------------------------------------------------------------
# resize(), around the stand-in engine
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name,target,scale", [
    ("badge.pes", "pes", 1.5), ("badge.pes", "dst", 0.6), ("logo.jef", "jef", 2.0),
    ("logo.vp3", "exp", 0.5), ("lettering.pes", "jef", 1.25), ("wolf.dst", "pes", 0.8),
])
def test_a_file_the_engine_rebuilds_is_restitched(engine, tmp_path, name, target, scale):
    done = run(engine, tmp_path, name, target, scale)
    assert done.method == "restitched" and done.why_scaled == ""
    sw, sh = done.source.size_mm
    rw, rh = done.result.size_mm
    assert rw == pytest.approx(sw * scale, abs=0.3) and rh == pytest.approx(sh * scale, abs=0.3)
    assert done.result.fmt == target and done.result.blocks == done.source.blocks
    assert done.check["ok"] and done.check["outline_within"] >= sr.FINAL_OUTLINE
    assert done.filename == f"{Path(name).stem}-{round(scale * 100)}pct.{target}"
    assert sc.read_design(_saved(tmp_path, done)).size_mm == done.result.size_mm
    # the two drawings are to the same scale: their pixel sizes are in the ratio of the designs
    before, after = (Image.open(_png(tmp_path, n, d)) for n, d in (("b", done.before_png), ("a", done.after_png)))
    assert after.width / before.width == pytest.approx((rw + 2) / (sw + 2), rel=0.03)
    steps = [s["step"] for s in done.steps]
    assert steps[0] == "import" and steps[-3:] == ["export same size", "resize", "export"]
    assert done.spacing == {"before": {"fill_row_mm": 0.25, "satin_mm": 0.4},
                            "after": {"fill_row_mm": 0.25, "satin_mm": 0.4}}
    assert done.found == [{"block": 1, "color": "#293133", "satin": 1, "fill": 1, "running": 0, "manual": 0}]


def _saved(tmp_path, done):
    path = tmp_path / done.filename
    path.write_bytes(done.data)
    return path


def _png(tmp_path, name, data):
    assert data.startswith(b"\x89PNG")
    path = tmp_path / f"{name}.png"
    path.write_bytes(data)
    return path


def test_the_engine_is_handed_the_copy_with_cuts(engine, tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CLI_LOG", str(log))
    run(engine, tmp_path, "wolf.dst", "dst", 1.5)
    first = json.loads(log.read_text().splitlines()[0])
    assert first[:2] == ["document", "import-machine"] and "--no-check" in first
    assert first[first.index("--file") + 1].endswith("engine-input.dst")


def test_a_doubled_underlay_is_corrected_before_sewing(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_MACHINE", "double-underlay")
    done = run(engine, tmp_path, "badge.pes", "pes", 1.5)
    assert done.method == "restitched"
    # the corrected drawing is opened as a new project, and that one is sewn
    assert [s["step"] for s in done.steps] == ["import", "open", "export same size", "resize", "export"]
    assert all("corrected.inkstitch-cli.json" in " ".join(s["args"]) for s in done.steps[1:])


@pytest.mark.parametrize("mode,why", [
    ("manual", "not recognised"),          # stitches the engine could not name
    ("shifted", "outline match"),          # the rebuilt design does not match at the original size
    ("shifted-resized", "finished file"),  # it matched, but the resized file does not
])
def test_a_file_that_cannot_be_rebuilt_is_scaled_within_ten_percent(engine, tmp_path, monkeypatch, mode, why):
    monkeypatch.setenv("FAKE_CLI_MACHINE", mode)
    done = run(engine, tmp_path, "badge.pes", "dst", 1.08)
    assert done.method == "scaled" and why in done.why_scaled
    assert len(done.result.points) == len(done.source.points) == 5983    # its own stitches
    assert done.result.size_mm[0] == pytest.approx(done.source.size_mm[0] * 1.08, abs=0.2)
    assert done.check["outline_within"] >= 0.99 and done.check["thread_ratio"] == pytest.approx(1.08, abs=0.01)
    assert "own stitches were scaled" in done.notes[0] and "8% further apart" in done.notes[0]
    assert done.spacing == {}


@pytest.mark.parametrize("mode", ["manual", "shifted", "shifted-resized"])
@pytest.mark.parametrize("scale", [1.5, 0.6])
def test_and_refused_beyond_ten_percent(engine, tmp_path, monkeypatch, mode, scale):
    monkeypatch.setenv("FAKE_CLI_MACHINE", mode)
    with pytest.raises(sr.ResizeLimited) as exc:
        run(engine, tmp_path, "badge.pes", "dst", scale)
    assert (exc.value.min_scale, exc.value.max_scale) == (0.9, 1.1)
    assert "up to 10% either way" in str(exc.value) and "from 50.4 to 61.6 mm wide" in str(exc.value)


def test_an_engine_failure_falls_back_too(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FAIL", "document import-machine")
    assert run(engine, tmp_path, "logo.exp", "pes", 0.95).method == "scaled"
    monkeypatch.setenv("FAKE_CLI_FAIL", "document resize")
    with pytest.raises(sr.ResizeLimited):
        run(engine, tmp_path, "logo.exp", "pes", 1.4)


@pytest.mark.parametrize("name,target,scale,status,text", [
    ("badge.pes", "pes", 2.5, 400, "between 50% and 200%"),
    ("badge.pes", "pes", 0.3, 400, "between 50% and 200%"),
    ("badge.pes", "pes", float("nan"), 400, "between 50% and 200%"),
    ("badge.pes", "pes", 1.002, 400, "already has"),
    ("badge.pes", "hus", 1.5, 400, "DST, PES, EXP or JEF"),
    ("badge.svg", "pes", 1.5, 415, "isn't a stitch file"),
])
def test_requests_that_are_refused_before_the_engine_runs(tmp_path, name, target, scale, status, text):
    with pytest.raises(sc.ConvertError) as exc:
        sr.read_source((FILES / "badge.pes").read_bytes(), name, target, scale, tmp_path)
    assert exc.value.status == status and text in str(exc.value)


def test_sizes_too_large_or_too_small_to_sew(tmp_path):
    pattern = pyembroidery.EmbPattern()
    for i in range(60):
        pattern.add_stitch_absolute(pyembroidery.STITCH, i * 40, (i % 2) * 30)   # 236 x 3 mm
    pattern.end()
    big = tmp_path / "wide.pes"
    pyembroidery.write(pattern, str(big))
    with pytest.raises(sc.ConvertError, match="up to 400 mm"):
        sr.read_source(big.read_bytes(), "wide.pes", "pes", 2.0, tmp_path)
    small = pyembroidery.EmbPattern()
    for i in range(30):
        small.add_stitch_absolute(pyembroidery.STITCH, (i % 2) * 100, i * 4)     # 10 x 11.6 mm
    small.end()
    tiny = tmp_path / "tiny.pes"
    pyembroidery.write(small, str(tiny))
    with pytest.raises(sc.ConvertError, match="too small to sew"):
        sr.read_source(tiny.read_bytes(), "tiny.pes", "pes", 0.5, tmp_path)


# ---------------------------------------------------------------------------
# The routes and the job
# ---------------------------------------------------------------------------
@pytest.fixture
def client(settings, engine, store):
    tools._hits.clear()
    with TestClient(app) as c:
        yield c


def post(client, name="badge.pes", target="pes", scale=1.5, data=None):
    data = (FILES / name).read_bytes() if data is None else data
    return client.post("/api/tools/resize", data={"target": target, "scale": str(scale)},
                       files={"file": (name, data, "application/octet-stream")})


def test_inspect_shows_the_file_and_stores_nothing(client, store):
    r = client.post("/api/tools/inspect", files={
        "file": ("wolf.dst", (FILES / "wolf.dst").read_bytes(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == {"filename": "wolf.dst", "format": "dst", "stitches": 16487, "width_mm": 84.2,
                              "height_mm": 89.8, "color_stops": 5, "trims": 1, "colors": None,
                              "thread_m": 49.91}
    assert body["has_colors"] is False and len(body["preview_colors"]) == 5
    assert body["preview"].startswith("data:image/png;base64,")
    assert not store.objects
    bad = client.post("/api/tools/inspect", files={"file": ("a.svg", b"<svg/>", "image/svg+xml")})
    assert bad.status_code == 415
    broken = client.post("/api/tools/inspect", files={"file": ("a.pes", b"nope", "application/octet-stream")})
    assert broken.status_code == 422


def test_resize_through_the_api(client, store):
    r = post(client)
    assert r.status_code == 202, r.text
    queued = r.json()
    assert queued["status"] == "queued" and queued["scale"] == 1.5 and queued["target"] == "pes"
    assert queued["source"] == {"filename": "badge.pes", "format": "pes", "stitches": 5983, "width_mm": 56.0,
                                "height_mm": 71.6, "color_stops": 2, "trims": 6,
                                "colors": ["#293133", "#D0A660"]}
    file_id = queued["id"]

    # the job ran once the upload was answered
    body = client.get(f"/api/tools/resize/{file_id}").json()
    assert body["status"] == "ready" and body["method"] == "restitched"
    assert body["filename"] == "badge-150pct.pes" and body["sheet_filename"] == "badge-150pct-colors.txt"
    assert body["result"]["width_mm"] == pytest.approx(84.0, abs=0.3)
    assert body["source"]["thread_m"] == pytest.approx(18.15, abs=0.05)
    assert body["result"]["thread_m"] > body["source"]["thread_m"]
    assert body["check"] == {"ok": True, "outline_within": 1.0}
    assert body["before"].startswith("data:image/png;base64,") and body["after"].startswith("data:image/png;base64,")
    assert body["expires_in_hours"] == 24
    # nothing for staff only reaches the page
    assert not {"steps", "why_scaled", "source_key"} & set(body)

    # the files are private; downloading needs an account
    assert client.get(f"/api/tools/files/{file_id}/download").status_code == 401
    store.tokens["tok"] = "user-1"
    signed = {"Authorization": "Bearer tok"}
    got = client.get(f"/api/tools/files/{file_id}/download", headers=signed).json()
    assert got["filename"] == "badge-150pct.pes"
    saved = store.objects[(STITCH_BUCKET, f"tools/{file_id}/badge-150pct.pes")][0]
    assert saved[:4] == b"#PES"
    sheet = client.get(f"/api/tools/files/{file_id}/download?sheet=true", headers=signed).json()
    assert sheet["filename"] == "badge-150pct-colors.txt"
    text = store.objects[(STITCH_BUCKET, f"tools/{file_id}/badge-150pct-colors.txt")][0].decode()
    assert "TEST BRAND color sheet" in text and "Made from:   badge.pes" in text
    # the workspace is gone
    assert not list(Path(os.environ["JOBS_ROOT"]).glob("tool-*"))


def test_a_file_that_cannot_be_rebuilt_reports_its_range(client, monkeypatch, store):
    monkeypatch.setenv("FAKE_CLI_MACHINE", "manual")
    file_id = post(client, scale=1.5).json()["id"]
    body = client.get(f"/api/tools/resize/{file_id}").json()
    assert body["status"] == "limited" and (body["min_scale"], body["max_scale"]) == (0.9, 1.1)
    assert "up to 10% either way" in body["message"]
    assert "not recognised" in read_meta(store, file_id)["why"]      # staff detail stays in storage
    assert "why" not in body
    store.tokens["tok"] = "user-1"
    assert client.get(f"/api/tools/files/{file_id}/download",
                      headers={"Authorization": "Bearer tok"}).status_code == 404
    # inside the range the same file is resized
    file_id = post(client, scale=1.1).json()["id"]
    body = client.get(f"/api/tools/resize/{file_id}").json()
    assert body["status"] == "ready" and body["method"] == "scaled"
    assert body["result"]["stitches"] == 5983 and "own stitches were scaled" in body["notes"][0]


def test_a_crash_is_reported_plainly(client, monkeypatch, store):
    monkeypatch.setattr("app.services.stitch_resize.resize",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    file_id = post(client).json()["id"]
    body = client.get(f"/api/tools/resize/{file_id}").json()
    assert body == {"id": file_id, "status": "failed", "source": body["source"], "target": "pes", "scale": 1.5,
                    "expires_in_hours": 24, "message": "Something went wrong on our side. Please try again."}
    assert "boom" in read_meta(store, file_id)["error"]


@pytest.mark.parametrize("name,target,scale,status,text", [
    ("badge.pes", "pes", 3, 400, "between 50% and 200%"),
    ("badge.pes", "pes", 1, 400, "already has"),
    ("badge.pes", "vp3", 1.5, 400, "DST, PES, EXP or JEF"),
    ("notes.txt", "pes", 1.5, 415, "isn't a stitch file"),
])
def test_bad_requests_store_nothing(client, store, name, target, scale, status, text):
    r = post(client, name, target, scale, data=(FILES / "badge.pes").read_bytes())
    assert r.status_code == status and text in r.json()["detail"]
    assert not store.objects


def test_a_damaged_file_is_refused(client, store):
    r = post(client, "broken.pes", data=b"not a stitch file at all")
    assert r.status_code == 422 and not store.objects


def test_unknown_expired_and_stuck_jobs(client, store):
    assert client.get("/api/tools/resize/nope").status_code == 404
    assert client.get("/api/tools/resize/" + "0" * 32).status_code == 404
    file_id = post(client).json()["id"]
    meta = read_meta(store, file_id)
    # a job that never finished: reported as failed after ten minutes, not left spinning
    write_meta(store, file_id, {**meta, "status": "working", "created_at":
                                (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()})
    body = client.get(f"/api/tools/resize/{file_id}").json()
    assert body["status"] == "failed" and "took too long" in body["message"]
    # a day later it is gone
    write_meta(store, file_id, {**meta, "created_at":
                                (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()})
    assert client.get(f"/api/tools/resize/{file_id}").status_code == 404
    # a converter file is not a resize
    converted = client.post("/api/tools/convert", data={"target": "dst"}, files={
        "file": ("badge.pes", (FILES / "badge.pes").read_bytes(), "application/octet-stream")}).json()["id"]
    assert client.get(f"/api/tools/resize/{converted}").status_code == 404


def test_resizes_are_rate_limited_apart_from_conversions(client, monkeypatch):
    monkeypatch.setattr(tools, "RESIZE_RATE_LIMIT", 2)
    assert post(client, scale=3).status_code == 400
    assert post(client, scale=3).status_code == 400
    assert post(client, scale=3).status_code == 429
    r = client.post("/api/tools/convert", data={"target": "dst"}, files={
        "file": ("badge.pes", (FILES / "badge.pes").read_bytes(), "application/octet-stream")})
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# JOB_RUNNER=cloud_tasks: the upload queues a task; the worker runs it
# ---------------------------------------------------------------------------
class FakeTasks:
    def __init__(self):
        self.created = []

    def create_task(self, parent, task):
        self.created.append((parent, task))


@pytest.fixture
def tasks_settings(settings, engine, monkeypatch):
    monkeypatch.setenv("JOB_RUNNER", "cloud_tasks")
    monkeypatch.setenv("TASKS_QUEUE", "projects/p/locations/us-central1/queues/digitize")
    monkeypatch.setenv("TASKS_WORKER_URL", "https://worker.example.run.app/")
    monkeypatch.setenv("TASKS_SERVICE_ACCOUNT", "tasks@p.iam.gserviceaccount.com")
    config.get_settings.cache_clear()
    yield config.get_settings()
    config.get_settings.cache_clear()


def test_cloud_tasks_queues_the_resize_and_the_worker_runs_it(tasks_settings, store, monkeypatch):
    tools._hits.clear()
    fake = FakeTasks()
    real_create = job_queue._create_task
    monkeypatch.setattr(job_queue, "_create_task",
                        lambda job_id, settings, client=None, path=None: real_create(job_id, settings, fake, path))
    with TestClient(app) as c:
        file_id = post(c).json()["id"]
        assert c.get(f"/api/tools/resize/{file_id}").json()["status"] == "queued"
        parent, task = fake.created[0]
        assert parent == "projects/p/locations/us-central1/queues/digitize"
        assert task["http_request"]["url"] == f"https://worker.example.run.app/internal/tools/resize/{file_id}/run"
        assert task["http_request"]["oidc_token"]["audience"] == "https://worker.example.run.app"

        worker = FastAPI()
        worker.include_router(internal.router)
        with TestClient(worker) as w:
            assert w.post(f"/internal/tools/resize/{file_id}/run").json() == {"id": file_id, "status": "ready"}
            # a repeated task does nothing
            before = dict(store.objects)
            assert w.post(f"/internal/tools/resize/{file_id}/run").json()["status"] == "ready"
            assert store.objects == before
            assert w.post("/internal/tools/resize/" + "0" * 32 + "/run").json()["status"] == "missing"
        assert c.get(f"/api/tools/resize/{file_id}").json()["status"] == "ready"


def test_a_queue_failure_is_said_at_once(tasks_settings, store, monkeypatch):
    tools._hits.clear()

    def boom(*a, **k):
        raise RuntimeError("queue down")

    monkeypatch.setattr(job_queue, "_create_task", boom)
    with TestClient(app) as c:
        r = post(c)
        assert r.status_code == 503 and "couldn't start" in r.json()["detail"]
    (meta,) = [json.loads(v[0]) for k, v in store.objects.items() if k[1].endswith("meta.json")]
    assert meta["status"] == "failed"


def test_the_job_never_raises(settings, engine, store):
    assert run_resize_job("0" * 32, store=store, settings=settings) == "missing"
