"""Upload -> digitize (fake CLI) -> preview -> checkout -> webhook -> download."""
import hashlib
import hmac
import json
import time
import types

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import cli_calls

TOKEN = "guest-0123456789abcdef"
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill="#c8102e" d="M0 0h10v10z"/></svg>'


@pytest.fixture
def client(settings, store):
    with TestClient(app) as c:
        yield c


def upload(client, **overrides):
    data = {"mode": "standard", "output_format": "dst", "target_width_mm": "100",
            "target_height_mm": "80", "session_token": TOKEN}
    files = {"artwork": ("logo.svg", SVG, "image/svg+xml")}
    data.update({k: v for k, v in overrides.items() if k != "files"})
    files = overrides.get("files", files)
    return client.post("/api/digitize", data=data, files=files)


def H(token=TOKEN):
    return {"X-Session-Token": token}


def sign(payload: bytes, secret="whsec_test_secret"):
    t = int(time.time())
    sig = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={t},v1={sig}"


def test_standard_svg_end_to_end(client, store, tmp_path, monkeypatch):
    r = upload(client, color_overrides=json.dumps({"#c8102e": "#000080"}))
    assert r.status_code == 202, r.text
    job_id = r.json()["job_id"]

    job = client.get(f"/api/jobs/{job_id}", headers=H()).json()
    assert job["status"] == "preview_ready", job
    assert job["watermarked_preview_url"].startswith("memory://previews/")
    assert "stitch_file_path" not in job and "session_token" not in job
    assert job["stitch_metadata"]["stitch_count"] == 4321
    assert job["stitch_metadata"]["color_stops"][0]["color"] == "#c8102e"
    assert job["price_total_cents"] == 1500

    calls = cli_calls(tmp_path)
    names = [" ".join(c[:2]) for c in calls]
    assert names.index("document open") < names.index("document prep") < names.index("tools shapes-to-satin")
    assert ["tools", "auto-run"] == calls[names.index("tools auto-run")][:2]
    s2s = calls[names.index("tools shapes-to-satin")]
    assert s2s[s2s.index("--ids") + 1] == "elem_1"  # 10 px square: 2.6 mm, satin
    # lint's untrimmed jump got a trim; lint isn't run again just to refresh its list
    trims = next(c for c in calls if c[:2] == ["params", "set"] and "--trim-after" in c)
    assert trims[trims.index("--ids") + 1] == "s1" and trims[-2:] == ["--trim-after", "true"]
    assert not [f for f in job["stitch_metadata"]["lint_findings"] if f["check"] == "jump_untrimmed"]
    # the digitizer's decisions ran: fabric settings, then overlaps once the order is final
    assert names.index("document set-fabric") < names.index("tools sequence") < names.index("tools auto-overlap")
    assert names.count("validate lint") == 1
    assert "preview realistic" in names and "preview generate" not in names
    assert "tools puff" not in names
    prep = calls[names.index("document prep")]
    assert prep[-2:] == ["--illustrator-rings", "satin"]

    # someone else can't see it, and it's not downloadable before payment
    assert client.get(f"/api/jobs/{job_id}", headers=H("guest-ffffffffffffffff")).status_code == 404
    assert client.get(f"/api/jobs/{job_id}/download", headers=H()).status_code == 402
    # ...but its owner may open it in the Design Studio: editing is free, saving is paid
    r = client.get(f"/api/jobs/{job_id}/studio-file", headers=H())
    assert r.status_code == 200 and r.content
    assert client.get(f"/api/jobs/{job_id}/studio-file", headers=H("guest-ffffffffffffffff")).status_code == 404

    created = {}

    def fake_create(**kw):
        created.update(kw)
        return types.SimpleNamespace(id="cs_test_1", url="https://checkout.stripe.test/cs_test_1")

    monkeypatch.setattr("stripe.checkout.Session.create", fake_create)
    r = client.post("/api/checkout", json={"job_id": job_id}, headers=H())
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    assert created["metadata"] == {"job_id": job_id, "order_id": order_id, "session_token": TOKEN}
    assert sum(i["price_data"]["unit_amount"] for i in created["line_items"]) == 1500

    event = {"type": "checkout.session.completed", "data": {"object": {
        "id": "cs_test_1", "payment_status": "paid", "amount_total": 1500,
        "customer_details": {"email": "buyer@example.com"}, "metadata": created["metadata"]}}}
    body = json.dumps(event).encode()
    assert client.post("/api/webhooks/stripe", content=body,
                       headers={"stripe-signature": "t=1,v1=bad"}).status_code == 400
    r = client.post("/api/webhooks/stripe", content=body, headers={"stripe-signature": sign(body)})
    assert r.status_code == 200, r.text
    # replay is harmless
    assert client.post("/api/webhooks/stripe", content=body,
                       headers={"stripe-signature": sign(body)}).status_code == 200

    order = client.get(f"/api/orders/{order_id}?session_id=cs_test_1").json()
    assert order["status"] == "paid" and order["download_token"]

    r = client.get(f"/api/jobs/{job_id}/download", headers=H())
    assert r.status_code == 200 and "stitch-files" in r.json()["url"]
    # another device with only the order's download token
    r = client.get(f"/api/jobs/{job_id}/download?bundle=true",
                   headers={"X-Order-Token": order["download_token"]})
    assert r.status_code == 200 and r.json()["filename"] == "design-all-formats.zip"
    assert client.get(f"/api/jobs/{job_id}/download", headers={"X-Order-Token": "wrong"}).status_code == 404

    # once the zip exists the studio gets its PES (PES keeps the thread colours)
    r = client.get(f"/api/jobs/{job_id}/studio-file", headers=H())
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('.pes"')


def test_puff_with_text_puffs_art_and_text_after_sequencing(client, tmp_path):
    r = upload(client, mode="3d_puff", text="ACE", font_id="archivo-black", text_height_mm="12")
    assert r.status_code == 202, r.text
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready", job
    assert job["price_puff_cents"] == 1000

    calls = cli_calls(tmp_path)
    names = [" ".join(c[:2]) for c in calls]
    puff = [c for c in calls if c[:2] == ["tools", "puff"]]
    assert "--dry-run" in puff[0] and "--dry-run" not in puff[1]
    assert puff[1][puff[1].index("--ids") + 1] == "s1,t1,t2"
    assert names.index("tools sequence") < names.index("tools puff")
    assert names.index("tools text-to-satin") < names.index("tools sequence")


def test_puff_refuses_non_puff_fonts_and_wrong_heights(client):
    r = upload(client, mode="3d_puff", text="Amy", font_id="lobster", text_height_mm="20")
    assert r.status_code == 422 and "puff" in r.text
    r = upload(client, mode="3d_puff", text="AMY", font_id="archivo-black", text_height_mm="5")
    assert r.status_code == 422 and "mm tall" in r.text
    r = upload(client, mode="3d_puff", text="AMY", font_source="custom",
               files={"custom_font": ("my.ttf", b"x", "font/ttf")})
    assert r.status_code == 422 and "flat satin" in r.text


def test_raster_shapes_are_split_by_thickness(client, tmp_path):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (300, 150), "red").save(buf, format="PNG")
    r = upload(client, files={"artwork": ("logo.png", buf.getvalue(), "image/png")})
    assert client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()["status"] == "preview_ready"
    s2s = [c for c in cli_calls(tmp_path) if c[:2] == ["tools", "shapes-to-satin"]][0]
    assert s2s[s2s.index("--ids") + 1] == "color_0"   # 4 mm bar: satin; 39 mm block stays fill


def test_text_color_reaches_the_cli(client, tmp_path):
    r = upload(client, files={}, text="AMY", font_id="anton", text_height_mm="15", text_color="#1F3A5F")
    assert r.status_code == 202, r.text
    t2s = [c for c in cli_calls(tmp_path) if c[:2] == ["tools", "text-to-satin"]][0]
    assert t2s[t2s.index("--color") + 1] == "#1f3a5f"


def test_raster_in_puff_traces_and_warns_without_upgrade(client, tmp_path):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (300, 100), "red").save(buf, format="PNG")
    r = upload(client, mode="3d_puff", files={"artwork": ("logo.png", buf.getvalue(), "image/png")})
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready", job
    assert any("vector" in w for w in job["stitch_metadata"]["warnings"])
    imp = [c for c in cli_calls(tmp_path) if c[:2] == ["document", "import-image"]][0]
    assert imp[imp.index("--width-mm") + 1] == "100"   # wide image: width limits the fit
    assert "--min-area-mm2" not in imp


def test_vectorize_upgrade_is_charged_only_for_raster(client, tmp_path):
    r = upload(client, vectorize_upgrade="true")
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["vectorize_upgrade"] is False and job["price_vectorize_cents"] == 0


def test_engine_failure_is_reported_plainly(client, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FAIL", "export file")
    r = upload(client)
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "failed"
    assert "couldn't turn this artwork into stitches" in job["error_message"]
    assert "engine exploded" not in job["error_message"]


def test_text_only_job(client, tmp_path):
    r = upload(client, files={}, text="Amelia", font_id="lobster", text_height_mm="15")
    assert r.status_code == 202, r.text
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready", job
    names = [" ".join(c[:2]) for c in cli_calls(tmp_path)]
    assert "tools shapes-to-satin" not in names
    t2s = [c for c in cli_calls(tmp_path) if c[:2] == ["tools", "text-to-satin"]][0]
    assert "--merge-joins" in t2s


def test_signed_in_user_owns_job(client, store):
    store.tokens["jwt-abc"] = "user-1"
    r = client.post("/api/digitize", headers={"Authorization": "Bearer jwt-abc"},
                    data={"mode": "standard", "output_format": "pes", "target_width_mm": "50",
                          "target_height_mm": "50"},
                    files={"artwork": ("a.svg", SVG, "image/svg+xml")})
    assert r.status_code == 202, r.text
    job_id = r.json()["job_id"]
    assert client.get(f"/api/jobs/{job_id}", headers={"Authorization": "Bearer jwt-abc"}).status_code == 200
    assert client.get(f"/api/jobs/{job_id}").status_code == 404


def test_guest_needs_token(client):
    r = client.post("/api/digitize", data={"mode": "standard", "output_format": "dst",
                                           "target_width_mm": "50", "target_height_mm": "50"},
                    files={"artwork": ("a.svg", SVG, "image/svg+xml")})
    assert r.status_code == 422


def test_preview_falls_back_to_plan_raster(client, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLI_FAIL", "preview realistic")
    r = upload(client)
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready"
    assert "preview generate" in [" ".join(c[:2]) for c in cli_calls(tmp_path)]


@pytest.mark.parametrize("height, expected_cy", [(10, 50.0), (20, 58.0)])
def test_text_sits_a_size_scaled_gap_under_the_artwork(client, tmp_path, monkeypatch, height, expected_cy):
    # Artwork bottom edge at 40 mm; the gap is max(5 mm, 0.4 x letter height).
    import app.services.digitizer as digitizer
    monkeypatch.setattr(digitizer, "design_bbox_mm", lambda _svg: (0.0, 0.0, 100.0, 40.0))
    r = upload(client, text="SMITH", font_id="anton", text_height_mm=str(height), target_height_mm="120")
    assert r.status_code == 202, r.text
    t2s = [c for c in cli_calls(tmp_path) if c[:2] == ["tools", "text-to-satin"]][0]
    assert float(t2s[t2s.index("--cy-mm") + 1]) == expected_cy


def test_small_puff_lettering_warns_with_findings(client):
    r = upload(client, mode="3d_puff", text="ABE", font_id="archivo-black", text_height_mm="10")
    assert r.status_code == 202, r.text
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready", job
    found = {(f["kind"], f["chars"]) for f in job["stitch_metadata"]["lettering_findings"]}
    assert ("counter", "B") in found and ("gap", "AB") in found
    assert any("B" in w and "mm" in w for w in job["stitch_metadata"]["warnings"])


def test_script_lettering_too_small_warns_about_closed_loops(client):
    r = upload(client, files={}, text="Amelia", font_id="lobster", text_height_mm="8")
    assert r.status_code == 202, r.text
    meta = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()["stitch_metadata"]
    assert [(f["kind"], f["chars"]) for f in meta["lettering_findings"]] == [("counter", "e")]


def test_puff_tells_buyer_which_parts_sew_flat(client):
    # Fake engine: s1, t1, t2 puff; the fill f1 and outlines r1, r2 stay flat.
    r = upload(client, mode="3d_puff", text="ACE", font_id="archivo-black", text_height_mm="12")
    meta = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()["stitch_metadata"]
    assert meta["puff_flat_parts"] == 3
    assert any("sew flat" in w and "3 shape(s)" in w for w in meta["warnings"])


def test_checkout_stripe_errors_are_plain_and_cors_readable(client, settings, monkeypatch):
    import stripe
    job_id = upload(client).json()["job_id"]
    origin = {"Origin": settings.web_base_url}

    def bad_key(**kw):
        raise stripe.AuthenticationError("Invalid API Key provided: sk_test_****")

    monkeypatch.setattr("stripe.checkout.Session.create", bad_key)
    r = client.post("/api/checkout", json={"job_id": job_id}, headers={**H(), **origin})
    assert r.status_code == 503 and "payment key was refused" in r.json()["detail"]
    assert r.headers["access-control-allow-origin"] == settings.web_base_url

    def crash(**kw):
        raise RuntimeError("boom")

    monkeypatch.setattr("stripe.checkout.Session.create", crash)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/checkout", json={"job_id": job_id}, headers={**H(), **origin})
    assert r.status_code == 500 and "Your design is saved" in r.json()["detail"]
    assert r.headers["access-control-allow-origin"] == settings.web_base_url


def test_puff_with_nothing_wide_enough_gets_the_puff_message(client, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_NO_PUFF", "1")
    r = upload(client, mode="3d_puff", text="ACE", font_id="archivo-black", text_height_mm="12")
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "failed"
    assert "too thin or too wide for 3D puff" in job["error_message"]


def _png(w=300, h=150):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "red").save(buf, format="PNG")
    return {"artwork": ("logo.png", buf.getvalue(), "image/png")}


def test_puff_too_thin_suggests_a_size_that_should_puff(client, monkeypatch):
    # Fake trace at 40 mm wide: the bar is about 1.6 mm, too thin to puff.
    monkeypatch.setenv("FAKE_CLI_NO_PUFF", "1")
    r = upload(client, mode="3d_puff", target_width_mm="40", target_height_mm="20", files=_png())
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "failed"
    assert "larger size below" in job["error_message"]
    retry = job["stitch_metadata"]["retry"]
    assert retry["flat"] is True
    w, h = retry["puff"]["width_mm"], retry["puff"]["height_mm"]
    assert 95 < w < 105 and abs(w / h - 2) < 0.01   # bar scaled to about 4 mm, proportions kept


def test_puff_too_thin_even_at_the_largest_size_offers_flat_only(client, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_NO_PUFF", "1")
    # a target no size up to 12 in can reach
    monkeypatch.setattr("app.services.digitizer.PUFF_TARGET_MM", 200.0)
    r = upload(client, mode="3d_puff", target_width_mm="40", target_height_mm="20", files=_png())
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "failed", job
    assert job["stitch_metadata"]["retry"] == {"flat": True}
    assert "even at the largest size" in job["error_message"]


def test_sizes_outside_the_range_are_refused(client):
    r = upload(client, target_width_mm="5", target_height_mm="80")
    assert r.status_code == 422 and "too small" in r.json()["detail"]
    r = upload(client, target_width_mm="400", target_height_mm="80")
    assert r.status_code == 422 and "too large" in r.json()["detail"]


def test_cors_allows_the_extra_site_address(monkeypatch, settings, store):
    import importlib

    import app.main as main
    monkeypatch.setenv("WEB_BASE_URL", "https://shop.example")
    monkeypatch.setenv("CORS_EXTRA_ORIGINS", "https://old.example/")
    from app.config import get_settings
    get_settings.cache_clear()
    m = importlib.reload(main)
    try:
        with TestClient(m.app) as c:
            for origin in ("https://shop.example", "https://old.example"):
                r = c.get("/api/health", headers={"Origin": origin})
                assert r.headers["access-control-allow-origin"] == origin
            r = c.get("/api/health", headers={"Origin": "https://evil.example"})
            assert "access-control-allow-origin" not in r.headers
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        importlib.reload(main)


# ---- Vectorize Artwork Upgrade with the AI redraw service ------------------
REDRAW = ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">'
          '<g id="background"><path fill="#ffffff" d="M0 256H1024V768H0Z"/></g>'
          '<path fill="{color}" d="M100 340H500V680H100Z"/>'      # a block, 106 mm wide at 96 px an inch: a fill
          '<path fill="{color}" d="M100 700H500V720H100Z"/></svg>')  # a 5 mm bar: a satin column


def raster_with_redraw(client, monkeypatch, *, url="https://vectorizer.example", color="#ff0000", error=None):
    """Upload a red block on white with the upgrade ticked; the service answers with REDRAW."""
    import io
    from PIL import Image, ImageDraw
    from app import config
    from app.services import ai_vectorizer
    from app.services.digitizer import Digitizer

    monkeypatch.setenv("VECTORIZER_URL", url)
    config.get_settings.cache_clear()
    asked = []

    def fake_redraw(image, settings):
        asked.append(image.name)
        if error:
            raise error
        return {"svg": REDRAW.format(color=color), "tokens": 120, "seconds": 3.0}

    def fake_render(self, svg, width, height):   # stands in for Inkscape: draws what REDRAW says
        out = svg.with_suffix(".png")
        im = Image.new("RGB", (1024, 512), "white")
        ImageDraw.Draw(im).rectangle([100, 84, 500, 424], fill=color)
        ImageDraw.Draw(im).rectangle([100, 444, 500, 464], fill=color)
        im.save(out)
        return out

    monkeypatch.setattr(ai_vectorizer, "redraw", fake_redraw)
    monkeypatch.setattr(Digitizer, "_render_png", fake_render)
    picture = Image.new("RGB", (600, 300), "white")
    ImageDraw.Draw(picture).rectangle([59, 49, 293, 248], fill="#ff0000")
    ImageDraw.Draw(picture).rectangle([59, 260, 293, 271], fill="#ff0000")
    buf = io.BytesIO()
    picture.save(buf, format="PNG")
    r = upload(client, vectorize_upgrade="true", files={"artwork": ("logo.png", buf.getvalue(), "image/png")})
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    return job, asked


def import_call(tmp_path):
    return [c for c in cli_calls(tmp_path) if c[:2] == ["document", "import-image"]][0]


def test_upgrade_sews_the_ai_redraw_from_its_own_shapes(client, store, tmp_path, monkeypatch):
    job, asked = raster_with_redraw(client, monkeypatch)
    assert job["status"] == "preview_ready", job
    assert asked == ["artwork.png"]
    calls = cli_calls(tmp_path)
    names = [" ".join(c[:2]) for c in calls]
    # opened like an uploaded SVG; never traced again (tracing a render of it roughened small lettering)
    assert "document import-image" not in names
    assert (names.index("document open") < names.index("document resize") < names.index("tools auto-knockout")
            < names.index("tools shapes-to-satin"))
    resize = calls[names.index("document resize")]
    assert resize[resize.index("--fit") + 1] == "100x80"
    # only the wide block is cut back under what covers it; the bar stays whole and becomes satin
    knockout = calls[names.index("tools auto-knockout")]
    assert [knockout[i + 1] for i, a in enumerate(knockout) if a == "--id"] == ["redraw-2"]
    s2s = calls[names.index("tools shapes-to-satin")]
    assert s2s[s2s.index("--ids") + 1] == "redraw-3" and "--keep-order" in s2s
    # between a redraw's shapes only hair-width moves go untrimmed (a thread joined R to I on a badge)
    trims = calls[names.index("tools optimize-trims")]
    assert trims[trims.index("--min-jump-mm") + 1] == "0.5"
    entry = [e for e in store.jobs[job["id"]]["pipeline_log"] if e["step"] == "ai redraw"][0]
    assert entry["used"] is True and entry["match"] > 0.95 and entry["tokens"] == 120
    assert job["price_vectorize_cents"] == 1200


def test_an_uploaded_svg_keeps_the_tools_own_sewing_order(client, tmp_path):
    upload(client, files={"artwork": ("logo.svg", SVG, "image/svg+xml")})
    s2s = [c for c in cli_calls(tmp_path) if c[:2] == ["tools", "shapes-to-satin"]][0]
    assert "--keep-order" not in s2s and not [c for c in cli_calls(tmp_path) if c[:2] == ["tools", "auto-knockout"]]
    assert not [c for c in cli_calls(tmp_path) if "--min-jump-mm" in c]


def test_the_stitch_file_is_written_and_checked_before_the_preview_is_drawn(client, store, tmp_path):
    # the final check may add trims, and the preview must show what the customer will get
    job_id = upload(client, files={"artwork": ("logo.svg", SVG, "image/svg+xml")}).json()["job_id"]
    names = [" ".join(c[:2]) for c in cli_calls(tmp_path)]
    assert names.index("export file") < names.index("preview realistic") < names.index("export zip")
    assert names.count("export file") == 1                     # not written twice when nothing changed
    # the test engine's stitch file is not a real one: the check says so and the order goes through
    log = store.jobs[job_id]["pipeline_log"]
    assert [e for e in log if e["step"] == "stray threads"][0].get("note")
    assert store.jobs[job_id]["status"] == "preview_ready"


def test_upgrade_falls_back_to_the_plain_trace_when_the_redraw_changed_the_picture(client, store, tmp_path, monkeypatch):
    job, _ = raster_with_redraw(client, monkeypatch, color="#0000ff")     # the model "recoloured" the block
    assert job["status"] == "preview_ready", job
    imp = import_call(tmp_path)
    assert imp[imp.index("--image") + 1].endswith("/input/artwork.png")
    assert imp[imp.index("--colors") + 1] == "5"
    entry = [e for e in store.jobs[job["id"]]["pipeline_log"] if e["step"] == "ai redraw"][0]
    assert entry["used"] is False and "doesn't match" in entry["note"] and entry["worst_patch_miss"] == 1.0


def test_upgrade_falls_back_when_the_service_is_asleep_or_broken(client, store, tmp_path, monkeypatch):
    from app.services.ai_vectorizer import VectorizerUnavailable
    job, asked = raster_with_redraw(client, monkeypatch, error=VectorizerUnavailable("ReadTimeout: 240s"))
    assert job["status"] == "preview_ready", job
    assert asked == ["artwork.png"]
    assert import_call(tmp_path)[import_call(tmp_path).index("--image") + 1].endswith("/input/artwork.png")
    entry = [e for e in store.jobs[job["id"]]["pipeline_log"] if e["step"] == "ai redraw"][0]
    assert entry == {"step": "ai redraw", "used": False, "note": "ReadTimeout: 240s", "seconds": entry["seconds"]}


def test_a_bug_in_the_redraw_step_never_fails_the_order(client, tmp_path, monkeypatch):
    job, _ = raster_with_redraw(client, monkeypatch, error=RuntimeError("boom"))
    assert job["status"] == "preview_ready", job
    assert import_call(tmp_path)[import_call(tmp_path).index("--image") + 1].endswith("/input/artwork.png")


def test_a_job_that_fails_with_the_redraw_runs_again_without_it(client, store, tmp_path, monkeypatch):
    # the engine chokes on a step only the redraw takes, as it did on a real puff "F"
    monkeypatch.setenv("FAKE_CLI_FAIL", "tools auto-knockout")
    job, asked = raster_with_redraw(client, monkeypatch)
    assert job["status"] == "preview_ready", job
    names = [" ".join(c[:2]) for c in cli_calls(tmp_path)]
    assert names.index("tools auto-knockout") < names.index("document import-image") and asked == ["artwork.png"]
    assert import_call(tmp_path)[import_call(tmp_path).index("--image") + 1].endswith("/input/artwork.png")
    notes = [e for e in store.jobs[job["id"]]["pipeline_log"] if e["step"] == "ai redraw"]
    assert [e["used"] for e in notes] == [True, False] and "running again without it" in notes[1]["note"]
    assert not any("similar font" in w for w in job["stitch_metadata"]["warnings"])


def test_the_service_is_not_called_when_it_is_switched_off(client, tmp_path, monkeypatch):
    job, asked = raster_with_redraw(client, monkeypatch, url="")
    assert job["status"] == "preview_ready", job
    assert asked == []
    imp = import_call(tmp_path)
    assert imp[imp.index("--image") + 1].endswith("/input/artwork.png") and imp[imp.index("--colors") + 1] == "5"


def test_the_service_is_not_called_without_the_upgrade(client, tmp_path, monkeypatch):
    import io
    from PIL import Image
    from app import config
    from app.services import ai_vectorizer
    monkeypatch.setenv("VECTORIZER_URL", "https://vectorizer.example")
    config.get_settings.cache_clear()
    monkeypatch.setattr(ai_vectorizer, "redraw", lambda *a: pytest.fail("called without the upgrade"))
    buf = io.BytesIO()
    Image.new("RGB", (300, 100), "red").save(buf, format="PNG")
    r = upload(client, files={"artwork": ("logo.png", buf.getvalue(), "image/png")})
    assert client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()["status"] == "preview_ready"


def test_vectorizer_client_sends_the_picture_and_reads_the_svg(tmp_path, monkeypatch):
    from app.config import Settings
    from app.services import ai_vectorizer
    picture = tmp_path / "artwork.jpg"
    picture.write_bytes(b"jpeg-bytes")
    seen = {}

    def post(url, data, headers, timeout):
        seen.update(url=url, data=data, headers=headers, timeout=timeout)
        return types.SimpleNamespace(status_code=200, text="", json=lambda: {"svg": "<svg></svg>", "tokens": 5, "seconds": 1.5})

    monkeypatch.setattr(ai_vectorizer.requests, "post", post)
    monkeypatch.setattr(ai_vectorizer, "_id_token", lambda audience: f"token-for-{audience}")
    settings = Settings(vectorizer_url="https://vec.example/", vectorizer_timeout_seconds=99)
    assert ai_vectorizer.redraw(picture, settings) == {"svg": "<svg></svg>", "tokens": 5, "seconds": 1.5}
    assert seen["url"] == "https://vec.example/vectorize" and seen["data"] == b"jpeg-bytes"
    assert seen["headers"] == {"Content-Type": "image/jpeg", "Authorization": "Bearer token-for-https://vec.example"}
    assert seen["timeout"] == (10, 99)

    # a refusal, a cut-off drawing or a reply without an SVG all mean "no redraw"
    for reply in (types.SimpleNamespace(status_code=422, text="no complete SVG", json=dict),
                  types.SimpleNamespace(status_code=200, text="", json=lambda: {"svg": "sorry"})):
        monkeypatch.setattr(ai_vectorizer.requests, "post", lambda *a, reply=reply, **k: reply)
        with pytest.raises(ai_vectorizer.VectorizerUnavailable):
            ai_vectorizer.redraw(picture, settings)
    assert ai_vectorizer.enabled(settings) and not ai_vectorizer.enabled(Settings(vectorizer_url=" "))


def test_the_preview_is_published_before_the_all_formats_zip(client, store, tmp_path, monkeypatch):
    """The zip costs an engine run nobody needs before they've seen the preview and paid."""
    from app.services import digitizer as d

    seen = {}
    real_bundle = d.Digitizer.bundle

    def bundle(self):
        seen.update(store.jobs[self.spec.job_id])   # the row as it stood while the zip was made
        return real_bundle(self)

    monkeypatch.setattr(d.Digitizer, "bundle", bundle)
    job_id = upload(client).json()["job_id"]
    assert seen["status"] == "preview_ready" and seen["preview_path"] and seen["stitch_file_path"]
    assert seen["stitch_bundle_path"] is None and seen["stitch_metadata"]["bundle_pending"] is True
    job = store.jobs[job_id]
    assert job["stitch_bundle_path"] == f"{job_id}/design-all-formats.zip"
    assert "bundle_pending" not in job["stitch_metadata"]
    timing = job["pipeline_log"][-1]
    assert timing["step"] == "timing" and timing["job_seconds"] >= 0
    assert timing["waited_for_worker_seconds"] is not None


def test_download_says_the_zip_is_coming_while_it_is_made(client, store):
    job_id = upload(client).json()["job_id"]
    store.jobs[job_id].update(is_paid=True, stitch_bundle_path=None,
                              stitch_metadata={**store.jobs[job_id]["stitch_metadata"], "bundle_pending": True})
    r = client.get(f"/api/jobs/{job_id}/download?bundle=true", headers=H())
    assert r.status_code == 409 and "still being made" in r.json()["detail"]
    assert client.get(f"/api/jobs/{job_id}/download", headers=H()).status_code == 200
    # a zip that failed for good is just missing
    store.jobs[job_id]["stitch_metadata"].pop("bundle_pending")
    assert client.get(f"/api/jobs/{job_id}/download?bundle=true", headers=H()).status_code == 404


def test_a_failed_zip_never_fails_the_order(client, store, monkeypatch):
    from app.services import digitizer as d

    def boom(self):
        raise RuntimeError("disk full")

    monkeypatch.setattr(d.Digitizer, "bundle", boom)
    job_id = upload(client).json()["job_id"]
    job = store.jobs[job_id]
    assert job["status"] == "preview_ready" and job["stitch_bundle_path"] is None
    assert "bundle_pending" not in job["stitch_metadata"]


def test_warm_is_a_no_op_without_cloud_tasks(client):
    r = client.post("/api/warm")
    assert r.status_code == 202 and r.json() == {"queued": False}


def test_svg_that_wraps_a_picture_is_traced(client, tmp_path, monkeypatch):
    """Canva / converter SVGs hold only an <image>: the engine traces the picture
    instead of opening an SVG with nothing to sew (failed live 2026-12-23)."""
    import io
    from PIL import Image
    from app.services import digitizer
    buf = io.BytesIO()
    Image.new("RGB", (400, 100), "magenta").save(buf, format="PNG")
    png = buf.getvalue()
    import base64
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           b'viewBox="0 0 400 100"><image width="400" height="100" xlink:href="data:image/png;base64,'
           + base64.b64encode(png) + b'"/></svg>')
    drawn = []

    def fake_draw(self, svg_path, w, h):
        drawn.append((w, h))
        out = self.ws.work / "picture.png"
        out.write_bytes(png)
        return out

    monkeypatch.setattr(digitizer.Digitizer, "_picture_svg_to_png", fake_draw)
    r = upload(client, files={"artwork": ("youth.svg", svg, "image/svg+xml")})
    job = client.get(f"/api/jobs/{r.json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready", job
    assert drawn == [(400.0, 100.0)]
    names = [c[:2] for c in cli_calls(tmp_path)]
    assert ["document", "import-image"] in names and ["document", "open"] not in names


def test_the_job_reports_each_stage_for_the_progress_bar(client, store, monkeypatch):
    from app.services import digitizer
    seen = []
    real = digitizer.ProgressReporter.start

    def start(self, stage):
        real(self, stage)
        row = store.get_job(self.job_id)
        seen.append((row["status"], row["progress"]["stage"], [d["stage"] for d in row["progress"]["done"]]))
    monkeypatch.setattr(digitizer.ProgressReporter, "start", start)

    job = client.get(f"/api/jobs/{upload(client).json()['job_id']}", headers=H()).json()
    stages = list(digitizer.STAGES)
    # while it ran: each stage in turn, with the ones before it finished
    assert seen == [("processing", s, stages[:i]) for i, s in enumerate(stages)]
    # afterwards: all of them done, each with its seconds, and the clock they were read from
    assert job["status"] == "preview_ready" and job["progress"]["stage"] is None
    assert [d["stage"] for d in job["progress"]["done"]] == stages
    assert all(d["seconds"] >= 0 for d in job["progress"]["done"])
    assert job["progress"]["started_at"] <= job["progress"]["finished_at"] <= job["server_time"]


def test_a_progress_write_that_fails_never_fails_the_order(client, store, monkeypatch):
    real = store.update_job

    def update_job(job_id, fields):
        if "progress" in fields:
            raise RuntimeError("no such column")
        return real(job_id, fields)
    monkeypatch.setattr(store, "update_job", update_job)
    job = client.get(f"/api/jobs/{upload(client).json()['job_id']}", headers=H()).json()
    assert job["status"] == "preview_ready" and job["progress"] is None


def test_a_job_run_again_starts_its_progress_from_the_top(client, store, tmp_path, monkeypatch):
    from app.services import digitizer
    reporter = digitizer.ProgressReporter(store, upload(client).json()["job_id"])
    for stage in ("read", "stitches", "order", "read", "stitches"):
        reporter.start(stage)
    reporter.finish()
    assert [d["stage"] for d in store.get_job(reporter.job_id)["progress"]["done"]] == ["read", "stitches"]


# --- thread weight (the CLI's document set-thread-weight, export worksheet) ---
def _zip(store, job_id):
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(store.download("stitch-files", f"{job_id}/design-all-formats.zip")))
    return {n: z.read(n) for n in z.namelist()}


def test_a_design_with_no_small_detail_uses_regular_thread(client, store, tmp_path):
    job_id = upload(client).json()["job_id"]
    meta = client.get(f"/api/jobs/{job_id}", headers=H()).json()["stitch_metadata"]
    assert meta["thread"] == {"needle": "75/11", "weights": [40]}
    assert meta["color_stops"][0]["weight"] == 40
    assert meta["extra_files"] == ["worksheet"]
    assert list(_zip(store, job_id)) == ["design.dst", "design.pes", "design.exp", "design.jef", "worksheet.pdf"]
    names = [" ".join(c[:2]) for c in cli_calls(tmp_path)]
    assert names.count("document set-thread-weight") == 1
    # spaced after everything that sets spacing, and before the file is written and checked
    assert (max(i for i, n in enumerate(names) if n in ("document set-fabric", "params auto-spacing", "tools optimize-trims"))
            < names.index("document set-thread-weight") < names.index("validate lint") < names.index("export file"))


def test_small_lettering_gets_60_weight_and_a_copy_for_regular_thread(client, store, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_SMALL_TEXT", "4.5")
    job_id = upload(client).json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}", headers=H()).json()
    meta = job["stitch_metadata"]
    assert meta["thread"] == {"needle": "65/9", "weights": [60]}
    assert meta["color_stops"][0]["weight"] == 60
    assert meta["extra_files"] == ["worksheet", "regular_thread"]
    assert not any("too small" in w for w in meta["warnings"])
    files = _zip(store, job_id)
    # the main files first: the Design Studio opens the first PES it finds
    assert next(n for n in files if n.endswith(".pes")) == "design.pes"
    assert files["design.dst"] == b"60" and files["worksheet.pdf"] == b"%PDF-60"
    assert files["only 40 weight thread/design.dst"] == b"40"
    assert files["only 40 weight thread/worksheet.pdf"] == b"%PDF-40"

    url = f"/api/jobs/{job_id}/download?extra=regular_thread"
    assert client.get(url, headers=H()).status_code == 402          # paid like every machine file
    store.jobs[job_id]["is_paid"] = True
    r = client.get(url, headers=H())
    assert r.status_code == 200 and r.json()["filename"] == "design-40-weight.dst"
    assert store.download("stitch-files", f"{job_id}/design-40-weight.dst") == b"40"
    assert client.get(f"/api/jobs/{job_id}/download?extra=worksheet", headers=H()).json()["filename"] == "worksheet.pdf"
    assert client.get(url, headers=H("someone-else-0123456789")).status_code == 404


def test_lettering_too_small_for_any_thread_is_said(client, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_SMALL_TEXT", "2.4")
    job_id = upload(client).json()["job_id"]
    warnings = client.get(f"/api/jobs/{job_id}", headers=H()).json()["stitch_metadata"]["warnings"]
    assert any("only 2.4 mm tall" in w for w in warnings)


def test_no_thread_pick_never_fails_the_order(client, store, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FAIL", "document set-thread-weight")
    job_id = upload(client).json()["job_id"]
    job = store.jobs[job_id]
    assert job["status"] == "preview_ready" and "thread" not in job["stitch_metadata"]
    assert job["stitch_metadata"]["extra_files"] == []
    assert len(_zip(store, job_id)) == 4


def test_a_failed_worksheet_keeps_the_regular_thread_copy(client, store, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_SMALL_TEXT", "4.5")
    monkeypatch.setenv("FAKE_CLI_FAIL", "export worksheet")
    job_id = upload(client).json()["job_id"]
    assert store.jobs[job_id]["stitch_metadata"]["extra_files"] == ["regular_thread"]
    store.jobs[job_id]["is_paid"] = True
    assert client.get(f"/api/jobs/{job_id}/download?extra=worksheet", headers=H()).status_code == 404


def test_an_extra_file_still_being_made_says_so(client, store):
    job_id = upload(client).json()["job_id"]
    job = store.jobs[job_id]
    job.update(is_paid=True, stitch_metadata={**job["stitch_metadata"], "extra_files": [], "bundle_pending": True})
    r = client.get(f"/api/jobs/{job_id}/download?extra=worksheet", headers=H())
    assert r.status_code == 409 and "still being made" in r.json()["detail"]
