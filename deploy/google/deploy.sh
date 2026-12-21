#!/usr/bin/env bash
# Build the API/engine image and roll it out to both Cloud Run services.
# Run from the repository root in Google Cloud Shell, after setup.sh has run
# once:
#   bash deploy/google/deploy.sh
# Safe to run again after every change to api/, fonts/ or shared/.
set -euo pipefail

# WEB_URL (the site's own domain) lives here once the domain is connected
[ -f deploy/google/project.env ] && . deploy/google/project.env
PROJECT_ID="${PROJECT_ID:-${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}}"
REGION="${REGION:-us-central1}"
[ -n "$PROJECT_ID" ] || { echo "Set the project first: gcloud config set project YOUR-PROJECT-ID"; exit 1; }
gcloud config set project "$PROJECT_ID" >/dev/null

PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/flossbox/api:latest"
RUN_SA="flossbox-run@$PROJECT_ID.iam.gserviceaccount.com"
TASKS_SA="flossbox-tasks@$PROJECT_ID.iam.gserviceaccount.com"
HOSTED_URL="https://flossbox--$PROJECT_ID.$REGION.hosted.app"
# The site's own domain once it's connected (deploy/google/project.env), else the hosted.app address
WEB_URL="${WEB_URL:-$HOSTED_URL}"
PREVIEWS_BUCKET="$PROJECT_ID-flossbox-previews"
FILES_BUCKET="$PROJECT_ID-flossbox-files"
QUEUE="projects/$PROJECT_ID/locations/$REGION/queues/flossbox-digitize"

echo "==> Building the image (about 10 minutes the first time)"
gcloud builds submit --config deploy/google/cloudbuild.yaml --region "$REGION" \
  --gcs-source-staging-dir "gs://$PROJECT_ID-flossbox-build/source" \
  --service-account "projects/$PROJECT_ID/serviceAccounts/flossbox-build@$PROJECT_ID.iam.gserviceaccount.com" .

COMMON_ENV="STORE_BACKEND=google,GOOGLE_PROJECT_ID=$PROJECT_ID,GCS_PREVIEWS_BUCKET=$PREVIEWS_BUCKET,GCS_FILES_BUCKET=$FILES_BUCKET,GCS_SIGNING_SERVICE_ACCOUNT=$RUN_SA,BRAND_NAME=My Digitize Studio,WEB_BASE_URL=$WEB_URL,CORS_EXTRA_ORIGINS=$HOSTED_URL,JOBS_ROOT=/tmp/digitize-jobs"

# Keep the AI redraw switched on if deploy/google/vectorizer.sh turned it on
# (--set-env-vars below would otherwise drop the setting).
VECTORIZER_URL="$(gcloud run services describe flossbox-vectorizer --region "$REGION" --format='value(status.url)' 2>/dev/null || true)"
WORKER_ENV="$COMMON_ENV,SERVICE_ROLE=worker,JOB_RUNNER=cloud_tasks,MAX_CONCURRENT_JOBS=1"
[ -n "$VECTORIZER_URL" ] && WORKER_ENV="$WORKER_ENV,VECTORIZER_URL=$VECTORIZER_URL"

echo "==> Deploying the worker (runs the stitch engine; not public)"
gcloud run deploy flossbox-worker \
  --image "$IMAGE" --region "$REGION" --service-account "$RUN_SA" \
  --no-allow-unauthenticated --port 8000 \
  --cpu 1 --memory 2Gi --concurrency 1 --timeout 1800 \
  --min-instances 0 --max-instances 3 --execution-environment gen2 \
  --set-env-vars "$WORKER_ENV" \
  --quiet
WORKER_URL="$(gcloud run services describe flossbox-worker --region "$REGION" --format='value(status.url)')"
gcloud run services add-iam-policy-binding flossbox-worker --region "$REGION" \
  --member "serviceAccount:$TASKS_SA" --role roles/run.invoker --quiet >/dev/null

echo "==> Deploying the API (public: the website and Stripe call it)"
gcloud run deploy flossbox-api \
  --image "$IMAGE" --region "$REGION" --service-account "$RUN_SA" \
  --allow-unauthenticated --port 8000 \
  --cpu 1 --memory 1Gi --concurrency 40 --timeout 60 \
  --min-instances 0 --max-instances 3 \
  --set-env-vars "$COMMON_ENV,SERVICE_ROLE=api,JOB_RUNNER=cloud_tasks,TASKS_QUEUE=$QUEUE,TASKS_WORKER_URL=$WORKER_URL,TASKS_SERVICE_ACCOUNT=$TASKS_SA" \
  --set-secrets "STRIPE_SECRET_KEY=STRIPE_SECRET_KEY:latest,STRIPE_WEBHOOK_SECRET=STRIPE_WEBHOOK_SECRET:latest" \
  --quiet
API_URL="$(gcloud run services describe flossbox-api --region "$REGION" --format='value(status.url)')"

echo
echo "API:     $API_URL   (health check: $API_URL/api/health)"
echo "Worker:  $WORKER_URL"
echo "Website: $WEB_URL"
echo "Project number: $PROJECT_NUMBER"
