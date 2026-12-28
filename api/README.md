# API

FastAPI service that wraps `cli-anything-inkstitch`. See `../ARCHITECTURE.md`.

## Run locally

```bash
cd api
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env      # fill in Supabase and Stripe keys
uvicorn app.main:app --reload --port 8000
```

Digitizing needs the CLI, Ink/Stitch and Inkscape on the machine. The easy way
is the Docker image, which installs all three:

```bash
docker build -f api/Dockerfile -t digitize-api .   # from the repository root
docker run --env-file api/.env -p 8000:8000 digitize-api
```

Without Docker on Debian/Ubuntu:

```bash
sudo apt-get install -y inkscape ghostscript libwayland-server0
mkdir -p ~/.config/inkscape/extensions
curl -sSL https://github.com/inkstitch/inkstitch/releases/download/v3.3.0/inkstitch-3.3.0-linux-x86_64.tar.xz \
  | tar -xJ -C ~/.config/inkscape/extensions
pip install "cli-anything-inkstitch[trace,satin,artwork] @ git+https://github.com/Eshu-Ruky/cli-anything-inkstitch@main"
cli-anything-inkstitch doctor
```

The Docker image installs the CLI at the commit pinned in `api/cli-version.txt`
(use `@<that commit>` above to match it). The **Update stitch engine** workflow
(`.github/workflows/cli-update.yml`) checks the CLI every hour; when it has
changed, it builds the image, runs the real-engine samples from
`scripts/smoke_real_engine.py`, and only if they all finish commits the new pin
to `main`, which redeploys the API. A failing CLI version opens an issue and is
not deployed.

`libwayland-server0` matters: the Ink/Stitch release bundles `libgbm.so.1`,
which links against it, and every engine call fails without it.

## Run real jobs through the engine

`scripts/smoke_real_engine.py` runs sample jobs through the real CLI,
Ink/Stitch and Inkscape inside the image, with an in-memory store instead of
Supabase:

```bash
docker build -f api/Dockerfile -t digitize-api .      # from the repository root
mkdir -m 777 -p /tmp/smoke
docker run --rm -v "$PWD/api/scripts:/scripts:ro" -v /tmp/smoke:/out digitize-api \
    python /scripts/smoke_real_engine.py               # or name cases: std_svg puff_text ...
```

Each case leaves its watermarked preview, stitch files, job row and workspace
in `/tmp/smoke/<case>/`.

## Stripe webhook in development

```bash
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

Put the printed `whsec_...` in `STRIPE_WEBHOOK_SECRET`.

## Tests

```bash
pytest
```

The tests use `tests/fake_cli.py` in place of the real CLI and an in-memory
store in place of Supabase, so they need neither.
