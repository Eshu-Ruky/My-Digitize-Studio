#!/usr/bin/env bash
# Open the site's Design Studio in a real browser, draw a shape and save it.
# The check comes from the CLI at the pinned commit, next to the editor's source.
# $1: folder for the saved design (sewn by api/scripts/smoke_studio.py in the updater).
set -euo pipefail
pin="$(tr -d '[:space:]' < api/cli-version.txt)"
site="$PWD/web/public/studio"
work="$(mktemp -d)"
curl -fsSL -o "$work/site-check.mjs" \
  "https://raw.githubusercontent.com/Eshu-Ruky/cli-anything-inkstitch/$pin/editor/scripts/site-check.mjs"
cd "$work"
npm install --silent --no-save playwright@1.64.1
npx playwright install --with-deps chromium > /dev/null
node site-check.mjs "$site" /studio/ "$1"
