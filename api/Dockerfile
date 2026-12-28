# Digitizing API: FastAPI + cli-anything-inkstitch + Ink/Stitch + Inkscape, headless.
# Build from the repository root (it copies fonts/ and shared/):
#   docker build -f api/Dockerfile -t digitize-api .
#   docker run --env-file .env -p 8000:8000 digitize-api
FROM python:3.12-slim-bookworm

# fail a RUN when any command in a pipe fails (a bad download must not untar as empty)
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

ARG INKSTITCH_VERSION=3.3.0

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/app \
    JOBS_ROOT=/var/digitize-jobs \
    FONTS_DIR=/srv/fonts \
    PRICING_FILE=/srv/shared/pricing.json

# - inkscape (Debian bookworm ships 1.2; the CLI needs 1.0+) for `preview
#   generate --raster`, realistic renders and PDF/EPS -> SVG; ghostscript for EPS.
# - libwayland-server0: the Ink/Stitch release bundles libgbm.so.1, which links
#   against it but doesn't ship it; without it every engine call fails
#   (cli-anything-inkstitch README, "Linux").
# - GTK 3 / SDL2 / X11 client libraries: the bundle imports wx for every
#   extension, even headless ones (the CLI's CI installs the same list).
# - fonts-dejavu-core: the preview watermark font.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      inkscape ghostscript libwayland-server0 \
      libgtk-3-0 libsdl2-2.0-0 libnotify4 libxtst6 libxss1 libxxf86vm1 libpulse0 \
      libgirepository-1.0-1 libssh-4 libxml2 \
      fonts-dejavu-core curl xz-utils git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --home-dir /home/app app \
 && mkdir -p /var/digitize-jobs && chown app /var/digitize-jobs
USER app

# Ink/Stitch into the user extension directory the CLI's binary discovery checks
# (~/.config/inkscape/extensions/inkstitch/bin/inkstitch).
RUN mkdir -p "$HOME/.config/inkscape/extensions" \
 && curl -fsSL "https://github.com/inkstitch/inkstitch/releases/download/v${INKSTITCH_VERSION}/inkstitch-${INKSTITCH_VERSION}-linux-x86_64.tar.xz" \
    | tar -xJ -C "$HOME/.config/inkscape/extensions"

ENV VIRTUAL_ENV=/home/app/venv PATH=/home/app/venv/bin:$PATH
RUN python -m venv "$VIRTUAL_ENV"

# The CLI with the extras the pipeline uses: trace (document import-image),
# satin (tools text-to-satin / shapes-to-satin) and artwork (artwork redraw).
# api/cli-version.txt pins the CLI commit. The "Update stitch engine" workflow
# moves the pin once a new CLI version passes the sample jobs, and that commit
# redeploys the site. Copying the file here means a new pin rebuilds from this
# step on; with a branch name, a cached layer would keep the old CLI forever.
# --build-arg CLI_REF=<branch or commit> overrides the pin for a one-off test.
ARG CLI_REF=
COPY --chown=app api/cli-version.txt /tmp/cli-version.txt
RUN ref="${CLI_REF:-$(tr -d '[:space:]' < /tmp/cli-version.txt)}" \
 && echo "Installing cli-anything-inkstitch at $ref" \
 && pip install --no-cache-dir \
    "cli-anything-inkstitch[trace,satin,artwork] @ git+https://github.com/Eshu-Ruky/cli-anything-inkstitch@${ref}"

# Exact param schemas (engine clamps, dropdown values) mined from the matching
# engine source; without it the CLI falls back to a bootstrap schema and says
# so on every payload (`schema_warning`).
RUN git clone -q --depth 1 --branch "v${INKSTITCH_VERSION}" https://github.com/inkstitch/inkstitch /tmp/inkstitch-src \
 && INKSTITCH_SOURCE=/tmp/inkstitch-src cli-anything-inkstitch schema extract \
 && rm -rf /tmp/inkstitch-src

WORKDIR /srv/api
COPY --chown=app api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app fonts /srv/fonts
COPY --chown=app shared /srv/shared
COPY --chown=app api/app ./app

# Prints the engine, schema and Inkscape checks in the build log (a missing
# system library shows up here). Not fatal: doctor also checks optional parts.
RUN cli-anything-inkstitch doctor || true

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
