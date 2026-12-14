# digitize-me

Upload-and-buy embroidery digitizing. Customers upload artwork or type a name,
choose **Standard Flat** or **3D Puff**, see a watermarked stitch preview with
an upfront price, pay as a guest or signed in, and download DST/PES/EXP/JEF
files. Digitizing is done by
[cli-anything-inkstitch](https://github.com/Eshu-Ruky/cli-anything-inkstitch)
(Ink/Stitch + Inkscape, headless).

Read [ARCHITECTURE.md](ARCHITECTURE.md) first.

| Path | What |
|---|---|
| `web/` | Next.js App Router, React, TypeScript, Tailwind. Landing + upload, `/preview/[jobId]`, `/order/[orderId]`, `/dashboard`, auth modal |
| `api/` | FastAPI: `POST /api/digitize`, `GET /api/jobs/{id}`, `POST /api/checkout`, `POST /api/webhooks/stripe`, `GET /api/orders/{id}`, `GET /api/jobs/{id}/download`. CLI adapter in `app/services/digitizer.py`. Dockerfile |
| `supabase/migrations/` | Tables, RLS, guest claiming, storage buckets |
| `fonts/` | Built-in OFL fonts and `catalog.json` (3D puff compatibility) |
| `shared/pricing.json` | Prices (placeholders), read by both apps |

## Setup

1. **Supabase**: create a project, run `supabase/migrations/*.sql` (or
   `supabase db push`). In Authentication → Providers enable Email (password),
   Google, Apple and Facebook, and add `<site>/auth/callback` to the redirect
   URLs. Leave magic links off.
2. **Stripe**: test keys in `.env`; webhook endpoint
   `<api>/api/webhooks/stripe` for `checkout.session.completed`,
   `checkout.session.async_payment_succeeded` and `checkout.session.expired`.
3. **Env**: copy `.env.example` to `web/.env.local` and `api/.env` and fill in.

   Where each Supabase value goes (dashboard → Project Settings → API Keys):

   | Value | Variable | Where it lives |
   |---|---|---|
   | Project URL | `NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_URL` | web host and API host |
   | Publishable key `sb_publishable_...` | `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | web host (public; sent to browsers, RLS protects the data) |
   | Secret key `sb_secret_...` | `SUPABASE_SECRET_KEY` | API host's environment settings only |

   The project URL and publishable key are already in `web/.env` (public
   values only, committed). The secret key bypasses Row Level Security: keep it out of the repo, out of
   any `NEXT_PUBLIC_` variable and out of chat. The older names
   `NEXT_PUBLIC_SUPABASE_ANON_KEY` and `SUPABASE_SERVICE_ROLE_KEY` still work.
   `NEXT_PUBLIC_` values are built into the site, so redeploy the web app
   after changing them.
4. **API**: see [api/README.md](api/README.md) (Docker image recommended).
5. **Web**:
   ```bash
   cd web && npm install && npm run dev
   ```

## Brand

There is no brand yet. `BRAND_NAME` / `NEXT_PUBLIC_BRAND_NAME` set the name
(navbar, footer, watermark) and `web/components/BrandLogo.tsx` is the logo
placeholder.

## Checks

```bash
cd api && pytest                      # pipeline, auth, checkout, webhook, download (fake CLI)
cd web && npm run typecheck && npm run lint && npm run build
```
