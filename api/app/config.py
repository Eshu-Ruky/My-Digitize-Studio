"""Settings, read from the environment (see .env.example at the repo root)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Shown in the watermark. Placeholder until the brand is chosen.
    brand_name: str = "BRAND_NAME"

    # Public URL of the web app, for Stripe redirects and CORS.
    web_base_url: str = "http://localhost:3000"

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

    max_upload_mb: int = 25
    signed_url_seconds: int = 300

    fonts_dir: Path = REPO_ROOT / "fonts"
    pricing_file: Path = REPO_ROOT / "shared" / "pricing.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
