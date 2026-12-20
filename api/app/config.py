"""Settings, read from the environment (see .env.example at the repo root)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Shown in the watermark. Placeholder until the brand is chosen.
    brand_name: str = "My Digitize Studio"

    # Public URL of the web app, for Stripe redirects and CORS.
    web_base_url: str = "http://localhost:3000"
    # Other site addresses the browser may call from (comma separated), e.g. the
    # hosted.app address after the site moves to its own domain.
    cors_extra_origins: str = ""

    # Where rows, files and sign-in live: "supabase" (the original setup) or
    # "google" (Firestore, Cloud Storage and Firebase Authentication).
    store_backend: str = "supabase"

    # ---- Google (store_backend=google) ----
    # The Google Cloud / Firebase project id. Firebase ID tokens are checked
    # against it, and Firestore lives in it.
    google_project_id: str = ""
    # Cloud Storage buckets. Previews are public (watermarked); stitch files
    # and uploaded artwork are private and reached only through signed URLs.
    gcs_previews_bucket: str = ""
    gcs_files_bucket: str = ""
    # Service account that signs download URLs (Cloud Run's runtime account).
    # Blank = the account the credentials belong to.
    gcs_signing_service_account: str = ""

    # ---- How a digitize job is run ----
    # "background": in this process after the upload returns (one server).
    # "cloud_tasks": queued in Google Cloud Tasks, which calls the worker
    # service's /internal/jobs/{id}/run and keeps it busy until the job ends.
    # Cloud Run gives no CPU to work left running after a response, so
    # "background" must not be used there.
    job_runner: str = "background"
    # "api" serves the public routes; "worker" serves only the job route that
    # Cloud Tasks calls (a separate Cloud Run service that is not public).
    service_role: str = "api"
    tasks_queue: str = ""            # projects/<p>/locations/<region>/queues/<q>
    tasks_worker_url: str = ""       # https://<worker>.run.app
    tasks_service_account: str = ""  # account Cloud Tasks signs its calls as

    supabase_url: str = ""
    # Server-only key that bypasses Row Level Security. New Supabase projects
    # call it the secret key (sb_secret_...); SUPABASE_SERVICE_ROLE_KEY is the
    # older name and still works. Set it in the host's environment settings,
    # never in a file in the repo.
    supabase_secret_key: str = ""
    supabase_service_role_key: str = ""

    @property
    def supabase_admin_key(self) -> str:
        return self.supabase_secret_key or self.supabase_service_role_key

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # Per-job workspaces live under here and are deleted after each job.
    jobs_root: Path = Path("/tmp/digitize-jobs")
    keep_workspaces: bool = False

    # cli-anything-inkstitch and Inkscape executables.
    cli_bin: str = "cli-anything-inkstitch"
    inkscape_bin: str = "inkscape"
    cli_timeout_seconds: int = 300
    max_concurrent_jobs: int = 2
    # The per-shape decisions a digitizer makes (services/stitch_decisions.py):
    # borders as satin sewn after their fill, a stitch direction for every fill,
    # fabric settings. STITCH_DECISIONS=false sews every design the old way.
    stitch_decisions: bool = True

    # ---- AI redraw for the Vectorize Artwork Upgrade (vectorizer/) ----
    # Address of the Unlimited-SVG service. Blank = off: the upgrade uses the
    # stricter trace settings alone, as it always has.
    vectorizer_url: str = ""
    # "google": call it with a Google ID token (a private Cloud Run service).
    # "none": no sign-in, for a service on your own machine.
    vectorizer_auth: str = "google"
    # The GPU sleeps when idle; the first picture waits for it to wake and load
    # the model. Past this the job carries on with the plain trace.
    vectorizer_timeout_seconds: int = 240
    # Ink/Stitch's own embroidery fonts (they ship with the engine). A level
    # line of redrawn lettering is sewn in the one that fits the customer's
    # letters best (services/stitch_fonts.py). Blank = off.
    stitch_fonts_dir: str = "/home/app/.config/inkscape/extensions/inkstitch/fonts/src"

    # ---- The free first design (routers/free.py) ----
    # The offer itself is switched in shared/pricing.json ("first_design_free"),
    # which the website reads too. This caps free designs from one internet
    # address in a day, against scripts that make accounts in bulk.
    free_designs_per_ip_per_day: int = 3

    max_upload_mb: int = 25
    signed_url_seconds: int = 300

    fonts_dir: Path = REPO_ROOT / "fonts"
    pricing_file: Path = REPO_ROOT / "shared" / "pricing.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
