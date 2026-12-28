# Google hosting

One Google Cloud / Firebase project (Blaze plan) runs everything, in
`us-central1`, where the free monthly amounts apply.

| Script | What it does |
|---|---|
| `setup.sh <project-id>` | One time: turns on the services, creates Firestore (+ index and deny-all rules), the two buckets, the Cloud Tasks queue, three service accounts and their roles, the Stripe secrets (asked for, hidden), allows the website's address for sign-in, then runs `deploy.sh`. Safe to run again. |
| `deploy.sh` | Builds the image with Cloud Build (`cloudbuild.yaml`) and deploys `flossbox-worker` (private, 2 GiB, one job at a time, 30 min) and `flossbox-api` (public, 1 GiB) with all their settings. |
| `cloudbuild-main.yaml` | Build + image-only rollout to both services, run by `.github/workflows/deploy-google.yml` on every change to `api/`, `fonts/`, `shared/` on main and after each "Update stitch engine" pin move. The workflow does nothing until `deploy/google/project.env` (`GCP_PROJECT_ID=…`, `GCP_PROJECT_NUMBER=…`, printed by `setup.sh`) is committed. |
| `vectorizer.sh on\|off\|status\|test\|share\|unshare` | Optional, paid, and never run automatically: builds the Unlimited-SVG redraw image (`cloudbuild-vectorizer.yaml`), starts `flossbox-vectorizer` (private, one NVIDIA L4, sleeps when idle, one instance at most) and sets `VECTORIZER_URL` on the worker; `off` removes both; `share` lets another Google project's Cloud Run service use it too. About $1.05 an hour while awake. See `vectorizer/README.md`. |

Service accounts:

* `flossbox-run`: both Cloud Run services. Firestore user, Cloud Tasks
  enqueuer, Secret Manager accessor, object admin on both buckets, token
  creator on itself (signs download links), and user of `flossbox-tasks`.
* `flossbox-tasks`: Cloud Tasks calls the worker as this account; it is the
  only one allowed to invoke `flossbox-worker`.
* `flossbox-vectorizer`: the redraw service only (created by `vectorizer.sh on`). No roles at all: the model's third-party code runs there.
* `flossbox-build`: Cloud Build. Artifact Registry writer, log writer, Cloud Run developer (image rollouts as `flossbox-run`).
* `flossbox-deploy`: GitHub Actions, through Workload Identity Federation (pool and provider `github`, limited to `Eshu-Ruky/My-Digitize-Studio` on `refs/heads/main`). Starts builds as `flossbox-build`; no key file exists.

The website is a Firebase App Hosting backend made in the Firebase console
(id `flossbox`, root directory `web`, branch `main`, region `us-central1`),
which gives it the address `https://flossbox--<project>.us-central1.hosted.app`
that `setup.sh` already allows for sign-in and CORS. Set
`NEXT_PUBLIC_API_URL` in its Environment settings to the API address that
`setup.sh` prints. With a custom domain later, rerun `deploy.sh` with
`WEB_URL=https://yourdomain` and add the domain under Authentication >
Settings > Authorized domains.

Copying data from Supabase: `api/scripts/migrate_supabase_to_google.py`
(count first, then `--apply`).

Costs to watch: set a budget alert in Billing. `--max-instances 3` on each
service and the queue's 3 concurrent dispatches cap how much runs at once.
