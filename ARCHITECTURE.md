# Architecture

An upload-and-buy embroidery digitizing site. A customer uploads artwork (or
types a name), picks **Standard Flat** or **3D Puff**, a size and a machine
format, sees a watermarked stitch preview with an upfront price, pays as a
guest or signed in, and downloads production files.

```
 Firebase App Hosting          Cloud Run: flossbox-api          Cloud Tasks          Cloud Run: flossbox-worker
┌──────────────┐  multipart   ┌───────────────────────┐ task  ┌──────────────┐ POST ┌────────────────────────────┐
│  web/        │ ───────────▶ │  api/ (FastAPI)       │ ────▶ │ flossbox-    │ ───▶ │ same image, SERVICE_ROLE=  │
│  Next.js     │ ◀─── JSON ── │  routers/ → services/ │       │ digitize     │      │ worker: digitizer.py →     │
│  App Router  │              │  SERVICE_ROLE=api     │       └──────────────┘      │ cli-anything-inkstitch     │
└─────┬────────┘              └──────┬─────────┬──────┘                             └────────────┬───────────────┘
      │ Firebase Auth                │ admin   │ Stripe SDK                                      │ admin
      │ (ID token → API)             ▼         ▼                                                 ▼
      │                 ┌──────────────────────────────────────────────────────────────────────────────────┐
      └───────────────▶ │ Firebase Authentication · Firestore (rules deny browsers) · Cloud Storage        │
                        │   <project>-flossbox-previews (public)   <project>-flossbox-files (private)      │
                        └──────────────────────────────────────────────────────────────────────────────────┘
                                         Stripe Checkout + webhooks → flossbox-api
```

`app/store.py` hides where rows, files and sign-in live: `STORE_BACKEND=google`
(`app/google_store.py`) or `supabase` (the original setup, kept until the data
is copied). `JOB_RUNNER=cloud_tasks` sends each job through the queue
(`services/job_queue.py`): Cloud Run gives a container no CPU after it has
answered, so a job must run inside a request. Locally and on a single server,
`JOB_RUNNER=background` runs it in the API process as before.

## Repository layout

| Path | What lives there |
|---|---|
| `web/` | Next.js App Router frontend (TypeScript, Tailwind) |
| `api/` | FastAPI service, the CLI adapter, watermarking, Stripe |
| `supabase/migrations/` | Tables, RLS policies, guest-claim function, storage buckets |
| `fonts/` | Built-in lettering fonts (OFL) and `catalog.json`, read by both apps |
| `vectorizer/` | Optional GPU service: the Unlimited-SVG model redraws a JPG/PNG as SVG for the Vectorize Artwork Upgrade. Off until `deploy/google/vectorizer.sh on` is run |

## The request flow

1. **Upload** (`web/app/page.tsx` → `POST /api/digitize`). The browser keeps an
   anonymous `session_token` (UUID, `localStorage` + a cookie) created on first
   upload. The form posts the artwork and/or a custom font, the mode, target
   size in mm, output format, colour overrides, text parameters and the
   `vectorize_upgrade` flag. The API writes the files into a fresh per-job
   workspace (`$JOBS_ROOT/<job_id>/`), inserts a `digitize_jobs` row
   (`status = queued`) and starts `run_digitize_job`: through the Cloud Tasks
   queue on Google (the inputs are copied to `inputs/<job>/` in the private
   bucket for the worker), or with FastAPI `BackgroundTasks` on one server.
2. **Digitize** (`api/app/services/digitizer.py`, below).
3. **Preview** (`/preview/[jobId]` polls `GET /api/jobs/{id}` every 2 s). The
   API returns status, stitch metadata, price and `watermarked_preview_url`.
   The private stitch file key never leaves the server.
4. **Checkout** (`POST /api/checkout`). Creates a `pending` order row and a
   Stripe Checkout Session whose line items are the base digitizing price, the
   3D puff surcharge and the vectorize upgrade, each as a separate line so the
   receipt reads plainly. Guests are not asked to sign in; Stripe collects the
   email. `metadata` carries `job_id`, `order_id`, `user_id` or `session_token`.
5. **Webhook** (`POST /api/webhooks/stripe`). Verifies the signature, then on
   `checkout.session.completed` marks the order `paid`, records amount and
   email, and sets `digitize_jobs.is_paid = true`. Handling is idempotent on
   `stripe_session_id`.
6. **Order page** (`/order/[orderId]?session_id=cs_...`) polls
   `GET /api/orders/{id}` until paid, then unlocks **Download**. It offers an
   optional sign-in so the files stay in the library.
7. **Download** (`GET /api/jobs/{id}/download`). Allowed when `is_paid` and
   the caller proves ownership by one of: a Firebase ID token whose user
   owns the job, the matching guest `session_token` (header
   `X-Session-Token`), or the order's `download_token` (header `X-Order-Token`). Returns a signed URL
   for the private `stitch-files` object that lives 5 minutes.

### Guest to account claiming

`POST /api/claim` (Firebase ID token + `X-Session-Token`) sets `user_id` on
every job and order with that `session_token` and no owner. The web app calls
it whenever a customer signs in (`web/components/AuthProvider.tsx` →
`web/lib/claim.ts`), so a guest who signs in before or after paying finds
their designs in `/dashboard`, which lists them from `GET /api/me/jobs`. Rows
already owned by another user are never moved.

## The CLI adapter boundary (`api/app/services/digitizer.py`)

Everything that knows about `cli-anything-inkstitch` lives in this one module.
Routers call a single function, `run_digitize_job(job_id)`, and get back rows
in the database and objects in storage. Nothing else in the service imports
`subprocess` or knows a CLI flag.

Inside the module:

* `CliRunner` runs one CLI command: root `--json` flag first (the CLI's rule
  1), absolute paths only, the job directory as `cwd`, a timeout, and stdout
  parsed as JSON. Exit codes map to typed errors (1 usage, 2 project/SVG,
  3 engine, 4 validation).
* `DigitizePlan` is built from the job row and lists the steps. The steps for
  each mode:

| Step | Standard Flat | 3D Puff |
|---|---|---|
| PDF/EPS input | `inkscape --export-type=svg --export-plain-svg` | same |
| Raster input | `document import-image` (CLI trace, no fee) | `document import-image` with cleaner settings when the vectorize upgrade is bought (or the AI redraw's own shapes when that service is on, below); otherwise the same trace plus a warning on the job |
| SVG input | colour overrides applied, then `document open` | same |
| Text only | blank px-unit canvas at the target size, then `document open` | same |
| Prep | `document prep --illustrator-rings satin` | same |
| Size | `document resize --fit WxH`, `document set-hoop` (smallest hoop with 10 mm to spare) | same |
| Context | `document set-context` (material, stretch, intent), `document set-fabric standard` | `set-context --intent "3D puff over 3 mm foam"` |
| Stitch types | measure every filled shape (`services/shape_widths.py`), `tools shapes-to-satin --ids` on the thin ones (mean width ≤ 7 mm, widest point ≤ 9 mm); thicker shapes stay fills. `tools auto-run` on running stitches | same, with puff limits (mean ≤ 12 mm, widest ≤ 20 mm): `tools puff` warns, splits or refuses each column itself |
| Lettering | `tools text-to-satin --font <ttf> --color <thread>`, centred under the artwork's bounding box with a gap of max(5 mm, 0.4 × letter height); the lettering check below runs first | same, puff-compatible fonts only |
| Order | `tools sequence --branch`, `tools optimize-trims` | same, **before** puff (the 3d-puff skill: never sequence after puff) |
| Puff | – | `tools puff --dry-run` to drop refused columns, then `tools puff --ids <satins>` (foam settings, end caps, stop before puff) |
| Thread | `document set-thread-weight auto`: 60 weight for a colour with small lettering or fine detail, 40 for the rest, and the stitches spaced for it | same (foam columns keep their own spacing) |
| Check | `validate fix`, `validate lint`; every `jump_untrimmed` finding gets `params set --trim-after true` on the element before the move, then lint again | same |
| Preview | `preview realistic --dpi 200` (the engine's thread render; falls back to `preview generate --raster`), `preview stats` | same, then puff shading (below) |
| Export | `export file --format <fmt>` and `export zip --formats dst,pes,exp,jef --threadlist` | same |
| Verify | `validate decode` on the primary file (stitches, size, colour changes) | same |

**Thread weight.** The pick is shown on the preview and order pages
(`stitch_metadata.thread`: needle and weights; `weight` on each colour stop).
After the preview is out, `Digitizer.bundle` adds `export worksheet`'s PDF to
the zip. When a colour needs 60 weight, it also runs `set-thread-weight 40`,
which puts the old spacing back, and adds every format again under
`only 40 weight thread/`, for customers who have no 60 weight thread. Both are
downloads of their own too: `GET /api/jobs/{id}/download?extra=worksheet` or
`extra=regular_thread`, listed in `stitch_metadata.extra_files`. Every one of
these steps is optional: a failure costs that extra, never the order. Files
made in the Design Studio have no pick.

**Design Studio** (`/studio`, `web/public/studio`). The browser editor, shared
with Model Studio. Its source and tests are in the CLI's repository (`editor/`);
this site keeps only the built copy, written by `cli-anything-inkstitch editor
install` with this site's name, logo and wording from `web/studio-site.json`.
Never edit `web/public/studio` by hand: the "Update stitch engine" workflow
replaces it when the CLI moves, and CI fails when it doesn't match the pin.

Saving posts the design to `POST /api/studio/export` twice: as stitches the
editor made (VP3) and as the design itself. The files made from those stitches
are stored first. Then a job has the engine sew the design (`document
import-design`, `services/studio_job.py`) and replaces them, while the preview
page waits. If the engine fails, or returns a design of another size or other
colours, the editor's own files stay, so a save never fails because of the
engine; `stitch_metadata.sewn_by` says which it was and `pipeline_log` why. More
than 20 files at once (a long list of team names) also keep the editor's stitches,
because the customer would wait too long. `services/hus_writer.py` writes HUS,
which pyembroidery can only read. The picture on the preview page is the editor's.

`api/scripts/smoke_real_engine.py` runs seven sample jobs (flat and puff,
SVG, PNG and lettering) through the real engine in the API image; see
`api/README.md`. Results from 2026-12-14 are in the PR that added it.

**Final check: no thread joins two objects** (`services/stray_threads.py`,
`Digitizer.verify_threads`). Every step before it plans by rule; this one
reads the finished stitch file, which is what the machine will sew. Each
colour block's stitches are drawn as thread-wide lines and merged into
"solid stitching"; a piece of thread is fine when it lies in its own block's
solid stitching, under stitching sewn later, or along an element that is
drawn as a line. Anything else that shows for 0.5 mm or more is a stray
thread: a stitch walked from one letter to the next, or a jump nobody
trimmed. The elements it leaves from get `trim_after`, the file is exported
and checked again, twice at most. It runs for every job, between `validate
lint` and the preview (so the preview shows the trims), and costs 1 to 4
seconds, plus one more export when it changes something. What it cannot fix
with a trim (a thread inside one shape, such as one fill with two islands)
stays and is counted in `stitch_metadata.stray_threads`; each round is a
`stray threads` entry in the pipeline log. If the file can't be read the
check says so in the log and the order goes through.

**Lettering check** (`services/lettering_check.py`). Before `text-to-satin`,
the adapter draws the customer's text from the font outlines at the ordered
height and measures each letter's enclosed openings (the inside of A, B, e)
and the gaps between neighbouring letters. Thread closes openings under
1 mm and gaps under 0.5 mm; puff foam needs about 3 mm and 1.5 mm. Script
fonts are meant to touch, so their gaps are skipped. Findings become
plain-English warnings plus `stitch_metadata.lettering_findings`; the job
still runs.

**Puff shading** (`services/puff_relief.py`). The realistic render is lit
flat, so puff looks like satin. After `tools puff`, the adapter repaints the
design with the puff columns and caps white and everything else black
(`svg_colors.paint_by_id`), renders that on black fabric (same geometry, so
the same crop), thresholds and closes it into a solid mask, then lights the
raised parts from one top-left source: a shadow cast down and right, light on
the top and left edges, shade on the bottom and right edges. The preview is padded
with fabric by the shadow's reach so a tight crop never cuts the shadow off,
and highlights scale the thread colour up to a 240/255 ceiling instead of
mixing in white, so pale and metallic thread keeps its colour. Parts that stay
flat in puff mode (fills too wide for a column, refused columns, outlines)
are counted in `stitch_metadata.puff_flat_parts` and the buyer is told before
paying. Any failure leaves the
preview unshaded; `stitch_metadata.puff_shaded` tells the page which legend
to show. This is a preview effect only; the stitch file is untouched.

Afterwards the adapter watermarks the PNG (`services/watermark.py`, Pillow:
tiled diagonal text, white at about a third opacity with a faint dark outline, sparse enough that the stitching stays readable), uploads it to
`previews/<job_id>/preview.png`, uploads the unwatermarked primary file and
bundle to `stitch-files/<job_id>/...`, writes metadata to the row and deletes
the workspace. Any step's failure sets `status = failed` with a plain-English
`error_message`; the CLI's own message is kept in `pipeline_log` for staff.

### SVG colour swaps

The browser (`web/lib/svg-colors.ts`) reads every `fill`, `stroke`,
`stop-color` and the same properties inside `style` attributes and `<style>`
blocks, normalises them to `#rrggbb`, and shows one swatch per colour. Changes
are applied live to the preview by rewriting those values in a copy of the SVG
string. The upload sends the **original** file plus `color_overrides`
(`{"#c8102e": "#000080"}`); the API applies the same mapping server side
(`services/svg_colors.py`) before `document open`, so the CLI sees the colours
the customer chose and the stored original stays untouched for re-orders.
For raster input the overrides are skipped (there are no colour nodes until
the trace runs).

### Text to vector

The customer types a line, picks a font and a letter height. The browser draws
it with `opentype.js` from the same TTF (`web/lib/text-to-path.ts`) to show the
shape and size, and sends `text_svg` (the path data) for the record. The API
does **not** stitch those outlines directly: it hands the font file and the
text to `tools text-to-satin`, which plans real satin columns per stroke and
checks every letter. That is why the font list is shared: the browser and the
CLI must use the same file.

3D Puff filtering uses `fonts/catalog.json`. The CLI's puff rule is satin
columns 3–7 mm wide (`skills/3d-puff/SKILL.md`, "Shapes that puff"). Each
built-in font carries a measured `stem_ratio` (stem width ÷ cap height,
`fonts/measure_stems.py`), so a font can puff at cap heights between
`3 / stem_ratio` and `7 / stem_ratio` mm. In 3D Puff mode the list shows only
`puff_compatible` fonts and the height input is clamped to that range. Uploaded
fonts are unknown, so they are listed in Standard Flat only and sew as flat
satin; the API refuses an uploaded font in 3D Puff mode.

### Raster to vector

`document import-image` is the CLI's colour tracer (vtracer, colour merge,
speck removal, thread-palette snap). In Standard Flat mode raster art goes
straight through it with no fee. In 3D Puff mode the site warns that puff works
best with clean vector paths and offers the paid **Vectorize Artwork Upgrade**.
Without the AI redraw the upgrade runs the tracer with stricter cleanup
(`--min-area-mm2 2`, `--min-width-mm 1`, `--simplify-mm 0.1`, 5 colours).

### AI redraw (Unlimited-SVG), optional

With `VECTORIZER_URL` set on the worker, the upgrade first asks the
`vectorizer/` service for a redraw. That service runs Baidu's
[Unlimited-SVG](https://github.com/baidu/Unlimited-SVG) model (MIT, 3.3 B
parameters) on an NVIDIA L4 in its own private Cloud Run service that sleeps
when idle. It returns an SVG drawn from scratch: clean shapes instead of JPG
noise, and lettering it has read rather than traced.

```
artwork.jpg ──▶ vectorizer /vectorize ──▶ redraw-raw.svg
                                            │ `artwork redraw` (CLI): crop to the picture, gradients to one
                                            │ colour, shadows and faint overlays dropped, <text> rebuilt as
                                            ▼ outlines in the closest built-in font
                                         redraw.svg, and a render of it (1024 px)
                                            │ the render against the artwork: ≥ 90 % overall and
                                            ▼ no patch more than 25 % off, else the redraw is dropped
                                `document open` on the redraw's own shapes, as for an uploaded SVG
```

The clean-up and the check are the CLI's (`artwork redraw`, `tools thicken`;
their rules and tests are in its repository), so Model Studio uses the same
ones. `services/redraw.py` runs them and reads the answer.

The redraw's shapes are sewn directly. At first (PR 19) a render of it was
traced again, so that the tracer flattened the model's stacked shapes; that
threw away what the redraw was for. Tracing 1024 pixels gave stair-stepped
outlines, letters under a millimetre wide came out ragged or were lost, and
pale lettering became holes in the fill under it. What the model's
screen-style drawing needs before it can sew is done explicitly instead:

* `artwork redraw` writes a copy for the engine: one plain path per
  shape in the picture's own coordinates, without the page the model paints
  first. Shapes in the page colour (the pale band between a badge's two
  rings) are cut out of what lies under them, since they stand for bare
  fabric. Rebuilt lettering always sews, whatever its colour.
* `tools auto-knockout` cuts each wide fill back under the shapes that cover
  it, so stacked colour areas sew once. Narrow shapes are left whole: a
  border ring notched where a ribbon crosses it no longer plans as satin.
* `tools shapes-to-satin --keep-order` keeps the drawing's layers in order.
  Gathered into one block per thread, a word moved next to the ring of its
  colour and the band between them sewed over it.
* Satin slivers the engine can't plan (two 0.03 mm rails inside an "&") are
  deleted before sewing; one fails the whole design in Ink/Stitch.
* Each letter of rebuilt lettering is its own shape (`redraw-lettering-1-3`).
  The engine sews one shape in one go and never trims inside it, so a line
  written as one shape had thread running from letter to letter, up to 27 mm
  across a word. As separate shapes the moves between letters are trimmed by
  `tools sequence` and `tools optimize-trims` like any others. For a redraw
  `optimize-trims` runs with `--min-jump-mm 0.5`: its default lets the needle
  walk any move of 2 mm or less, which left a thread from an R to the I
  beside it.
* A line whose typical letter stroke is under 0.9 mm at the ordered size is
  thickened evenly, at most 0.2 mm a side, before sewing. The engine sews a
  stroke under 0.8 mm as one line of running stitch, which gave a word three
  thin S's among satin letters. The buyer is told the lettering was made
  slightly bolder.

A redraw fills the size the customer asked for with the design itself, as an
uploaded SVG does. A traced picture fits the whole picture, margins included.

**Lettering fonts.** Rebuilt lettering is outlines in one of the fonts in
`fonts/`, chosen by how well it overlaps the customer's own letters. Each
level line is also tried in Ink/Stitch's own embroidery fonts
(`services/stitch_fonts.py`): they ship with the engine, were digitized by
hand and sew cleaner. Every font whose licence allows paid work and that sews
at that size is composed in a scratch project and scored by the same overlap;
one replaces the outline only when it scores at least 45 % and no more than 5
points behind the outline font. On the test designs (2026-12-19) none did:
few of those fonts sew at 5 to 10 mm, and they are display and handwriting
faces, not logo typefaces. Lettering on a curve always stays an outline
(`font compose` sets level lines only). `STITCH_FONTS_DIR=` (blank) turns the
step off; it costs about 5 seconds a line.

The model is generative, so it sometimes changes the artwork: on two of the
six test logos (2026-12-18) it moved or recoloured a part. A customer's logo
must not change, so `artwork redraw` compares the redraw with the upload patch by
patch and the pipeline falls back to the plain upgrade trace when they
differ. The same fallback covers a sleeping or failing service, a drawing
the model didn't finish, and lettering that can't be rebuilt. Nothing in
this step can fail a job, and a job that fails later with a redraw in it
(the engine once found puff columns in a traced "F" but not in the model's
cleaner one) is run once more without it. The reason is recorded as the
`ai redraw` entry of the job's `pipeline_log`.

Three things the buyer is told on the preview page when they apply:
lettering was set again in a similar font, thin lettering was made slightly
bolder, and shading was simplified to one thread colour per area.

The service is not part of the automatic deploy. `deploy/google/vectorizer.sh
on|off|status` builds it, starts it and points the worker at it, or removes
it; `share` lets Model Studio's API use it too. See `vectorizer/README.md` for cost and limits.

## Free tools: the stitch file converter

`/tools/convert` (`web/components/tools/Converter.tsx` → `POST /api/tools/convert`,
`api/app/routers/tools.py`) turns a machine file into DST, PES, EXP or JEF.
It never calls the stitch engine: `api/app/services/stitch_convert.py` reads
the upload with pyembroidery (MIT), writes the target, reads the target back
and compares the two needle point by needle point. The answer carries that
comparison, a flat drawing of the thread (PNG data URL) and any note about
thread colours. A file that does not match its original is refused.

* **Who may do what.** Converting and the preview are open to guests. The
  download (`GET /api/tools/files/{id}/download`, `?sheet=true` for the colour
  sheet) needs a signed-in account and returns a 5-minute signed URL.
* **Storage.** No database row: the file, its colour sheet and a `meta.json`
  go to `tools/<id>/` in the private bucket. The API refuses them after 24
  hours and a bucket rule deletes them after a day (`deploy/google/setup.sh`).
* **Limits.** 10 MB, 200,000 stitches, 30 conversions per address in ten
  minutes (counted in memory, so per server instance).
* **Formats.** Read: PES, DST, JEF, EXP, VP3, XXX, PEC, each tested against
  files the engine sewed (`api/tests/stitch_files/`). JEF is read and written
  with trims as three zero-length jumps, the convention the engine's own JEF
  files use; the library's defaults drop trims on writing and invent them on
  reading.

## Free tools: the stitch file resizer

`/tools/resize` (`web/components/tools/Resizer.tsx`) changes the size of a
machine file and keeps its stitch density. Scaling needle points does not:
at 150 % the same stitches cover more than twice the area. So the engine
rebuilds the design (`api/app/services/stitch_resize.py`):

1. `document import-machine` reads the file back into satin columns, fills and
   running lines, with the spacing, angle and underlay it measures from the
   stitches. Two corrections are made around it: a jump the file carries
   without a cut gets a cut first (`cut_carried_jumps`; the importer would
   otherwise rebuild the dragged thread as a sewn line), and an underlay angle
   written once per section of a fill is kept once (`single_underlay_angles`;
   "90 90" sews the underlay twice). Both belong in the CLI in the end.
2. **Gate.** The rebuilt design is sewn at the original size and measured
   against the upload, colour by colour (`measure`): at least 97 % of the
   outline within 0.5 mm, thread length within 10 %. Any stitches the importer
   could not name (manual-stitch paths) fail it outright.
3. Pass: `document resize --scale`, `export file`, and the finished file is
   measured against the upload's outline at the new size (`final_gate`).
   Allowed from 50 % to 200 %.
4. Fail (either gate, or an engine error): the file's own needle points are
   scaled with pyembroidery, only from 90 % to 110 %. Outside that range the
   answer is `limited`, with the range, and nothing is written.

* **Flow.** `POST /api/tools/inspect` (figures and a drawing as soon as a file
  is chosen; nothing stored). `POST /api/tools/resize` checks the request,
  stores the upload and queues the job; `GET /api/tools/resize/{id}` reports
  `queued`, `working`, `ready`, `limited` or `failed`. The job needs the
  engine, so on Google it runs on the worker through Cloud Tasks
  (`/internal/tools/resize/{id}/run`), like a digitize job.
* **Storage.** As the converter: `tools/<id>/` in the private bucket holds the
  upload, `meta.json` (status and, for staff, the engine's steps and why a
  file was not rebuilt), `result.json` (what the page shows) and the files.
  Same 24 hours, same signed-in download route.
* **Limits.** 10 MB, 200,000 stitches, 8 to 400 mm on the longer side, 10
  resizes per address in ten minutes.
* **Testing.** `api/tests/test_stitch_resize.py` runs everything around the
  engine with the stand-in CLI. `api/scripts/smoke_resize.py` runs the sample
  stitch files through the real engine and fails if a file that should be
  re-stitched is not.

## Moving heavy geometry out later

The contract that the web app and the routers depend on is:

* HTTP: `POST /api/digitize`, `GET /api/jobs/{id}`, `POST /api/checkout`,
  `POST /api/webhooks/stripe`, `GET /api/orders/{id}`,
  `GET /api/jobs/{id}/download`.
* Data: the `digitize_jobs` row (status, `stitch_metadata`, storage keys).
* Code: `run_digitize_job(job_id)`.

Heavy steps (path offsetting, satin planning, raster tracing, puff cap
building) are today done inside the CLI. Each is one `CliRunner` call in the
plan, so a step can be swapped for a compiled Rust binary
(`geom offset --in a.svg --out b.svg --json`) or an HTTP microservice by
replacing that step's runner, as long as it reads and writes the same SVG in
the job workspace. Because routers only see `run_digitize_job`, the
background task can also move to a separate worker process or queue
(the job row already carries every input) without touching Next.js or the
endpoint shapes. The workspace is a directory of files on purpose: it can be a
mounted volume shared with a worker container.

## Scaling notes

* On Google, the worker service runs one job per instance (concurrency 1,
  1 CPU, 2 GiB) and scales from zero to 3; the queue sends at most 3 at once.
  Raise both together. A job that outlives its worker is retried once by
  Cloud Tasks.
* With `JOB_RUNNER=background`, `BackgroundTasks` runs in the API process and
  `MAX_CONCURRENT_JOBS` (a semaphore, default 2) keeps a small box
  responsive; jobs left in `processing` by a crash are reset to `failed` at
  start-up.
* Workspaces are deleted after each job; `KEEP_WORKSPACES=1` keeps them for
  debugging.
* Previews are public (watermarked); stitch files are only ever reached
  through a short-lived signed URL.
