"""HTTP face of the Unlimited-SVG redraw service.

    POST /vectorize   body: the picture's bytes (PNG or JPG)
                      200 {"svg": "<svg ...>", "tokens": 638, "seconds": 9.4}
                      422 the model didn't finish the drawing in its limits
                      400 not a readable picture
    GET  /health      {"ready": true|false}

The port opens at once and the model loads in the background (about a minute
on a cold start); a /vectorize call that arrives early waits for it. The
service has no sign-in of its own: deploy it private and let Cloud Run check
callers (deploy/google/vectorizer.sh).
"""
from __future__ import annotations

import io
import logging
import threading

from fastapi import FastAPI, HTTPException, Request
from PIL import Image

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("vectorizer")

MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 60_000_000

app = FastAPI(title="Unlimited-SVG redraw")
_ready = threading.Event()
_state: dict = {}


def _load() -> None:
    try:
        from .engine import Engine
        _state["engine"] = Engine()
    except Exception as exc:  # reported on every request rather than crash-looping the instance
        log.exception("model failed to load")
        _state["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        _ready.set()


@app.on_event("startup")
def start_loading() -> None:
    threading.Thread(target=_load, name="load-model", daemon=True).start()


@app.get("/health")
def health() -> dict:
    return {"ready": "engine" in _state, **({"error": _state["error"]} if "error" in _state else {})}


@app.post("/vectorize")
async def vectorize(request: Request) -> dict:
    body = await request.body()
    if not body:
        raise HTTPException(400, "Send the picture as the request body.")
    if len(body) > MAX_BYTES:
        raise HTTPException(413, "The picture is over 32 MB.")
    try:
        image = Image.open(io.BytesIO(body))
        if image.width * image.height > MAX_PIXELS:
            raise ValueError("too many pixels")
        image.load()
    except Exception as exc:
        raise HTTPException(400, f"Not a readable picture: {exc}") from exc
    return await _run(image)


async def _run(image: Image.Image) -> dict:
    from starlette.concurrency import run_in_threadpool

    await run_in_threadpool(_ready.wait)
    if "engine" not in _state:
        raise HTTPException(503, _state.get("error", "model not loaded"))
    from .engine import Incomplete
    try:
        return await run_in_threadpool(_state["engine"].redraw, image)
    except Incomplete as exc:
        raise HTTPException(422, str(exc)) from exc
