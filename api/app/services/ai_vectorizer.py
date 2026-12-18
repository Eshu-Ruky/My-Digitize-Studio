"""Ask the Unlimited-SVG service (`vectorizer/`) to redraw a picture as SVG.

The service is its own Cloud Run service with a GPU; it sleeps when nobody is
using it and takes a minute or two to wake. It is private: this side proves
who it is with a Google ID token, the same way Cloud Tasks calls the worker.
With `VECTORIZER_URL` unset the feature is off and nothing here runs.
"""
from __future__ import annotations

import logging
from pathlib import Path

import requests

from ..config import Settings

log = logging.getLogger(__name__)

CONTENT_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


class VectorizerUnavailable(Exception):
    """No redraw came back (asleep too long, busy, crashed, or cut off mid-drawing)."""


def enabled(settings: Settings) -> bool:
    return bool(settings.vectorizer_url.strip())


def _id_token(audience: str) -> str:
    import google.auth.transport.requests
    from google.oauth2 import id_token
    return id_token.fetch_id_token(google.auth.transport.requests.Request(), audience)


def redraw(image: Path, settings: Settings) -> dict:
    """POST the picture; returns {"svg": str, "tokens": int, "seconds": float}."""
    base = settings.vectorizer_url.strip().rstrip("/")
    headers = {"Content-Type": CONTENT_TYPES.get(image.suffix.lower(), "application/octet-stream")}
    try:
        if settings.vectorizer_auth == "google":
            headers["Authorization"] = f"Bearer {_id_token(base)}"
        reply = requests.post(f"{base}/vectorize", data=image.read_bytes(), headers=headers,
                              timeout=(10, settings.vectorizer_timeout_seconds))
    except Exception as exc:  # no network, no credentials, timed out while the GPU woke up
        raise VectorizerUnavailable(f"{type(exc).__name__}: {exc}") from exc
    if reply.status_code != 200:
        raise VectorizerUnavailable(f"HTTP {reply.status_code}: {reply.text[:300]}")
    try:
        body = reply.json()
        svg = body["svg"]
    except Exception as exc:
        raise VectorizerUnavailable(f"unreadable reply: {exc}") from exc
    if not isinstance(svg, str) or "<svg" not in svg:
        raise VectorizerUnavailable("reply has no SVG")
    return {"svg": svg, "tokens": body.get("tokens"), "seconds": body.get("seconds")}
