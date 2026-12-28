# My Digitize Studio

Upload-and-buy embroidery digitizing. Customers upload artwork or type a name,
choose **Standard Flat** or **3D Puff**, see a watermarked stitch preview with
an upfront price, pay as a guest or signed in, and download DST/PES/EXP/JEF
files. Digitizing is done by
[cli-anything-inkstitch](https://github.com/Eshu-Ruky/cli-anything-inkstitch)
(Ink/Stitch + Inkscape, headless).

Read [ARCHITECTURE.md](ARCHITECTURE.md) first.

| Path | What |
|---|---|
| `web/` | Next.js App Router, React, TypeScript, Tailwind. The Design Studio at `/studio` (`public/studio`, installed from the CLI). Landing + upload, `/preview/[jobId]`, `/order/[orderId]`, `/dashboard`, auth modal |
| `api/` | FastAPI: `POST /api/digitize`, `GET /api/jobs/{id}`, `POST /api/checkout`, `POST /api/webhooks/stripe`, `GET /api/orders/{id}`, `GET /api/jobs/{id}/download`, `GET /api/me/jobs`, `POST /api/claim`; `POST /api/studio/export`; worker: `POST /internal/jobs/{id}/run`, `POST /internal/studio/{id}/run`. CLI adapter in `app/services/digitizer.py`. Dockerfile |
| `deploy/google/`, `firebase/` | Google setup and deploy scripts, Firestore rules and indexes |
| `supabase/migrations/` | The original Supabase schema (until the data is copied to Google) |
| `fonts/` | Built-in OFL fonts and `catalog.json` (3D puff compatibility) |
| `shared/pricing.json` | Prices (placeholders), read by both apps |

## Hosting (Google)

Everything runs on one Google/Firebase project (see
[deploy/google/README.md](deploy/google/README.md)):

| Part | Google service |
|---|---|
| Website (`web/`) | Firebase App Hosting, root directory `web`, backend id `flossbox` |
| API (`api/`, `SERVICE_ROLE=api`) | Cloud Run service `flossbox-api` (public) |
| Stitch engine (same image, `SERVICE_ROLE=worker`) | Cloud Run service `flossbox-worker` (private), fed by the Cloud Tasks queue `flossbox-digitize` |
| Sign-in | Firebase Authentication: Google and email/password only, no magic links |
| Designs and orders | Firestore (rules deny every browser; only the API reads and writes) |
| Previews, stitch files, uploads | Cloud Storage: `<project>-flossbox-previews` (public), `<project>-flossbox-files` (private, signed links) |
| Stripe keys | Secret Manager |

First time: `bash deploy/google/setup.sh <project-id>` in Cloud Shell. After
that, every change on `main` deploys itself: the website through App Hosting,
the API and engine through `.github/workflows/deploy-google.yml` (also after
each stitch-engine pin move). `bash deploy/google/deploy.sh` redeploys by hand.

The Supabase code (`STORE_BACKEND=supabase`, `supabase/migrations/`) stays
until the data has been copied with `api/scripts/migrate_supabase_to_google.py`.

## Local development

1. **API**: see [api/README.md](api/README.md). Without Google credentials it
   still runs its tests against an in-memory store; `STORE_BACKEND=google`
   needs `GOOGLE_PROJECT_ID`, `GCS_PREVIEWS_BUCKET`, `GCS_FILES_BUCKET` and
   Application Default Credentials (`gcloud auth application-default login`).
2. **Web**: set the `NEXT_PUBLIC_FIREBASE_*` values from Firebase console >
   Project settings > Your apps (public values) and `NEXT_PUBLIC_API_URL` in
   `web/.env.local`, then:
   ```bash
   cd web && npm install && npm run dev
   ```
3. **Stripe**: test keys; webhook endpoint `<api>/api/webhooks/stripe` for
   `checkout.session.completed`, `checkout.session.async_payment_succeeded`
   and `checkout.session.expired`.

## Brand

The brand is **My Digitize Studio** (Ruky's company name). `BRAND_NAME` (API)
and `NEXT_PUBLIC_BRAND_NAME` (web) set the name shown in the navbar, footer,
page titles and preview watermark; both default to My Digitize Studio. There is
no logo yet: `web/components/BrandLogo.tsx` is the placeholder.

The Google resource ids (App Hosting backend `flossbox`, Cloud Run services
`flossbox-api` / `flossbox-worker`, buckets, queue, service accounts) keep the
old working name on purpose. Customers never see them, and renaming them means
rebuilding the Google setup.

## Checks

```bash
cd api && pytest                      # pipeline, auth, checkout, webhook, download (fake CLI)
# Firestore tests run when the emulator is up:
#   gcloud emulators firestore start --host-port=127.0.0.1:8085 &
#   FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 pytest tests/test_google.py
cd web && npm run typecheck && npm run lint && npm run build
```
