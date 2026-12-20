#!/usr/bin/env bash
# One-time Google setup for My Digitize Studio, then the first deploy.
#
# Run in Google Cloud Shell (the >_ button in console.cloud.google.com), in a
# Firebase project that is on the Blaze plan:
#   git clone https://github.com/Eshu-Ruky/My-Digitize-Studio && cd My-Digitize-Studio
#   bash deploy/google/setup.sh YOUR-PROJECT-ID
#
# It asks for the Stripe keys itself (typed text stays hidden) and stores them
# in Secret Manager; they never go in a file or a chat. Safe to run again: every
# step skips what already exists.
set -euo pipefail

PROJECT_ID="${1:-${PROJECT_ID:-}}"
if [ -z "$PROJECT_ID" ]; then
  read -rp "Firebase project ID (Project settings > General): " PROJECT_ID
fi
REGION="${REGION:-us-central1}"     # Cloud Run, Storage and Firestore free amounts apply here
export PROJECT_ID REGION

# Stop early, in plain words, if the project ID is wrong or billing is off.
if ! gcloud projects describe "$PROJECT_ID" >/dev/null 2>&1; then
  echo
  echo "There's no project with the ID \"$PROJECT_ID\" that you can use."
  echo "Your project IDs (the first column):"
  gcloud projects list --format='table(projectId, name)' 2>/dev/null || true
  echo "Run the line again with the right ID at the end."
  exit 1
fi
gcloud config set project "$PROJECT_ID" >/dev/null 2>&1
gcloud services enable cloudbilling.googleapis.com >/dev/null 2>&1 || true
BILLING="$(gcloud billing projects describe "$PROJECT_ID" --format='value(billingEnabled)' 2>/dev/null || echo unknown)"
if [ "$BILLING" = "False" ] || [ "$BILLING" = "false" ]; then
  echo
  echo "Billing isn't on for $PROJECT_ID yet. In the Firebase console, switch the"
  echo "project from Spark to Blaze, then run this line again."
  exit 1
fi

RUN_SA="flossbox-run@$PROJECT_ID.iam.gserviceaccount.com"
TASKS_SA="flossbox-tasks@$PROJECT_ID.iam.gserviceaccount.com"
PREVIEWS_BUCKET="$PROJECT_ID-flossbox-previews"
FILES_BUCKET="$PROJECT_ID-flossbox-files"
WEB_URL="${WEB_URL:-https://flossbox--$PROJECT_ID.$REGION.hosted.app}"
export WEB_URL

step() { echo; echo "==> $*"; }

step "Turning on the Google services My Digitize Studio uses"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  cloudtasks.googleapis.com firestore.googleapis.com secretmanager.googleapis.com iam.googleapis.com \
  iamcredentials.googleapis.com storage.googleapis.com identitytoolkit.googleapis.com \
  firebaserules.googleapis.com

step "Database (Firestore)"
if ! gcloud firestore databases describe --database="(default)" >/dev/null 2>&1; then
  gcloud firestore databases create --database="(default)" --location="$REGION" --type=firestore-native
fi
if ! gcloud firestore indexes composite list --format='value(name)' 2>/dev/null | grep -q .; then
  gcloud firestore indexes composite create --collection-group=digitize_jobs \
    --field-config=field-path=user_id,order=ascending \
    --field-config=field-path=created_at,order=descending --async
fi

step "Database rules: no browser may read or write (the API does it all)"
TOKEN="$(gcloud auth print-access-token)"
RULES_JSON="$(python3 -c 'import json,sys; print(json.dumps({"source":{"files":[{"name":"firestore.rules","content":open("firebase/firestore.rules").read()}]}}))')"
RULESET="$(curl -fsS -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -H "x-goog-user-project: $PROJECT_ID" \
  "https://firebaserules.googleapis.com/v1/projects/$PROJECT_ID/rulesets" -d "$RULES_JSON" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])')"
RELEASE="projects/$PROJECT_ID/releases/cloud.firestore"
if ! curl -fsS -X PATCH -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -H "x-goog-user-project: $PROJECT_ID" "https://firebaserules.googleapis.com/v1/$RELEASE" \
     -d "{\"release\":{\"name\":\"$RELEASE\",\"rulesetName\":\"$RULESET\"}}" >/dev/null 2>&1; then
  curl -fsS -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    -H "x-goog-user-project: $PROJECT_ID" "https://firebaserules.googleapis.com/v1/projects/$PROJECT_ID/releases" \
    -d "{\"name\":\"$RELEASE\",\"rulesetName\":\"$RULESET\"}" >/dev/null
fi

step "Service accounts"
for sa in flossbox-run flossbox-tasks flossbox-build flossbox-deploy; do
  gcloud iam service-accounts describe "$sa@$PROJECT_ID.iam.gserviceaccount.com" >/dev/null 2>&1 \
    || gcloud iam service-accounts create "$sa" --display-name "FlossBox ${sa#flossbox-}"
done
for role in roles/datastore.user roles/cloudtasks.enqueuer roles/secretmanager.secretAccessor; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$RUN_SA" \
    --role "$role" --condition=None --quiet >/dev/null
done
# the image builder: read the uploaded source, push the image, write build logs
BUILD_SA="flossbox-build@$PROJECT_ID.iam.gserviceaccount.com"
for role in roles/artifactregistry.writer roles/logging.logWriter roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$BUILD_SA" \
    --role "$role" --condition=None --quiet >/dev/null
done
# ...and roll the new image out to both services (as flossbox-run)
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$BUILD_SA" \
  --role roles/run.developer --condition=None --quiet >/dev/null
gcloud iam service-accounts add-iam-policy-binding "$RUN_SA" --member "serviceAccount:$BUILD_SA" \
  --role roles/iam.serviceAccountUser --quiet >/dev/null
# sign download links as itself, and queue tasks that run as the tasks account
gcloud iam service-accounts add-iam-policy-binding "$RUN_SA" --member "serviceAccount:$RUN_SA" \
  --role roles/iam.serviceAccountTokenCreator --quiet >/dev/null
gcloud iam service-accounts add-iam-policy-binding "$TASKS_SA" --member "serviceAccount:$RUN_SA" \
  --role roles/iam.serviceAccountUser --quiet >/dev/null

step "File storage: public previews, private stitch files and uploads"
gcloud storage buckets describe "gs://$PREVIEWS_BUCKET" >/dev/null 2>&1 \
  || gcloud storage buckets create "gs://$PREVIEWS_BUCKET" --location "$REGION" --uniform-bucket-level-access
gcloud storage buckets add-iam-policy-binding "gs://$PREVIEWS_BUCKET" --member allUsers \
  --role roles/storage.objectViewer --quiet >/dev/null
gcloud storage buckets describe "gs://$FILES_BUCKET" >/dev/null 2>&1 \
  || gcloud storage buckets create "gs://$FILES_BUCKET" --location "$REGION" \
       --uniform-bucket-level-access --public-access-prevention
# customers' uploaded artwork is only needed while the job runs: delete after 30 days.
# Files from the free tools (converter) are offered for 24 hours: delete after a day.
cat > /tmp/flossbox-lifecycle.json <<'JSON'
{"rule": [{"action": {"type": "Delete"}, "condition": {"age": 30, "matchesPrefix": ["inputs/"]}},
          {"action": {"type": "Delete"}, "condition": {"age": 1, "matchesPrefix": ["tools/"]}}]}
JSON
gcloud storage buckets update "gs://$FILES_BUCKET" --lifecycle-file=/tmp/flossbox-lifecycle.json >/dev/null
for b in "$PREVIEWS_BUCKET" "$FILES_BUCKET"; do
  gcloud storage buckets add-iam-policy-binding "gs://$b" --member "serviceAccount:$RUN_SA" \
    --role roles/storage.objectAdmin --quiet >/dev/null
done

step "Job queue (Cloud Tasks)"
if gcloud tasks queues describe flossbox-digitize --location "$REGION" >/dev/null 2>&1; then
  gcloud tasks queues update flossbox-digitize --location "$REGION" \
    --max-concurrent-dispatches 3 --max-attempts 2 >/dev/null
else
  gcloud tasks queues create flossbox-digitize --location "$REGION" \
    --max-concurrent-dispatches 3 --max-attempts 2
fi

step "Build source uploads (deleted after 7 days)"
gcloud storage buckets describe "gs://$PROJECT_ID-flossbox-build" >/dev/null 2>&1 \
  || gcloud storage buckets create "gs://$PROJECT_ID-flossbox-build" --location "$REGION" \
       --uniform-bucket-level-access --public-access-prevention
cat > /tmp/flossbox-build-lifecycle.json <<'JSON'
{"rule": [{"action": {"type": "Delete"}, "condition": {"age": 7}}]}
JSON
gcloud storage buckets update "gs://$PROJECT_ID-flossbox-build" --lifecycle-file=/tmp/flossbox-build-lifecycle.json >/dev/null
gcloud storage buckets add-iam-policy-binding "gs://$PROJECT_ID-flossbox-build" \
  --member "serviceAccount:flossbox-build@$PROJECT_ID.iam.gserviceaccount.com" \
  --role roles/storage.objectViewer --quiet >/dev/null

step "Image storage (Artifact Registry)"
gcloud artifacts repositories describe flossbox --location "$REGION" >/dev/null 2>&1 \
  || gcloud artifacts repositories create flossbox --location "$REGION" --repository-format docker

step "Stripe keys (stored in Secret Manager)"
put_secret() {  # name, prompt
  local value=""
  if gcloud secrets describe "$1" >/dev/null 2>&1; then
    read -rsp "$2 (press Enter to keep the one already saved): " value; echo
    [ -z "$value" ] && return 0
  else
    gcloud secrets create "$1" --replication-policy automatic >/dev/null
    read -rsp "$2: " value; echo
    [ -z "$value" ] && value="not-set-yet"
  fi
  printf '%s' "$value" | gcloud secrets versions add "$1" --data-file=- >/dev/null
}
put_secret STRIPE_SECRET_KEY "Stripe secret key (starts sk_live_ or sk_test_)"
if ! gcloud secrets describe STRIPE_WEBHOOK_SECRET >/dev/null 2>&1; then
  gcloud secrets create STRIPE_WEBHOOK_SECRET --replication-policy automatic >/dev/null
  printf 'not-set-yet' | gcloud secrets versions add STRIPE_WEBHOOK_SECRET --data-file=- >/dev/null
fi

step "Sign-in: allow the website's address"
TOKEN="$(gcloud auth print-access-token)"
WEB_HOST="${WEB_URL#https://}"
python3 - "$PROJECT_ID" "$TOKEN" "$WEB_HOST" <<'PY' || echo "   (couldn't update; add $WEB_HOST under Authentication > Settings > Authorized domains)"
import json, sys, urllib.request
project, token, host = sys.argv[1:4]
url = f"https://identitytoolkit.googleapis.com/admin/v2/projects/{project}/config"
headers = {"Authorization": f"Bearer {token}", "x-goog-user-project": project,
           "Content-Type": "application/json"}
cfg = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers)))
domains = cfg.get("authorizedDomains", [])
if host not in domains:
    body = json.dumps({"authorizedDomains": domains + [host]}).encode()
    req = urllib.request.Request(url + "?updateMask=authorizedDomains", data=body, headers=headers, method="PATCH")
    urllib.request.urlopen(req)
print("   allowed:", host)
PY

step "First deploy"
bash deploy/google/deploy.sh

step "Automatic deploys from GitHub (main branch of Eshu-Ruky/My-Digitize-Studio only)"
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
DEPLOY_SA="flossbox-deploy@$PROJECT_ID.iam.gserviceaccount.com"
# GitHub sends the repository's current name, so this must follow a rename
# (the repo was called Eshu-Ruky/digitize-me until 2026-12-17).
REPO="Eshu-Ruky/My-Digitize-Studio"
WIF_CONDITION="assertion.repository == '$REPO' && assertion.ref == 'refs/heads/main'"
gcloud iam workload-identity-pools describe github --location global >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools create github --location global --display-name "GitHub"
if gcloud iam workload-identity-pools providers describe github --workload-identity-pool github \
    --location global >/dev/null 2>&1; then
  # already there from an earlier run: make sure it names the current repository
  gcloud iam workload-identity-pools providers update-oidc github --workload-identity-pool github \
    --location global --attribute-condition "$WIF_CONDITION" --quiet >/dev/null
else
  gcloud iam workload-identity-pools providers create-oidc github --workload-identity-pool github \
    --location global --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition "$WIF_CONDITION"
fi
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO" \
  --quiet >/dev/null
# start builds as flossbox-build, upload the source, and follow the build log
for role in roles/cloudbuild.builds.editor roles/serviceusage.serviceUsageConsumer roles/logging.viewer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$DEPLOY_SA" \
    --role "$role" --condition=None --quiet >/dev/null
done
gcloud iam service-accounts add-iam-policy-binding "$BUILD_SA" --member "serviceAccount:$DEPLOY_SA" \
  --role roles/iam.serviceAccountUser --quiet >/dev/null
# objectAdmin to upload; legacyBucketReader because `gcloud builds submit`
# also reads the bucket itself (storage.buckets.get) before uploading
for role in roles/storage.objectAdmin roles/storage.legacyBucketReader; do
  gcloud storage buckets add-iam-policy-binding "gs://$PROJECT_ID-flossbox-build" \
    --member "serviceAccount:$DEPLOY_SA" --role "$role" --quiet >/dev/null
done

API_URL="$(gcloud run services describe flossbox-api --region "$REGION" --format='value(status.url)')"
echo
echo "------------------------------------------------------------------"
echo "Stripe: Developers > Webhooks > Add endpoint"
echo "  URL:    $API_URL/api/webhooks/stripe"
echo "  Events: checkout.session.completed, checkout.session.async_payment_succeeded,"
echo "          checkout.session.expired"
echo "Then copy the endpoint's signing secret (whsec_...)."
read -rsp "Paste the signing secret here (or press Enter to do it later): " WHSEC; echo
if [ -n "$WHSEC" ]; then
  printf '%s' "$WHSEC" | gcloud secrets versions add STRIPE_WEBHOOK_SECRET --data-file=- >/dev/null
  # a new revision picks up the new secret version
  gcloud run services update flossbox-api --region "$REGION" \
    --update-secrets "STRIPE_WEBHOOK_SECRET=STRIPE_WEBHOOK_SECRET:latest" --quiet >/dev/null
  echo "Saved."
fi
echo
echo "Send this line to Claude in the thread (not secret), to switch on automatic deploys:"
echo "  GCP_PROJECT_ID=$PROJECT_ID GCP_PROJECT_NUMBER=$PROJECT_NUMBER"
echo
echo "Done. In the Firebase console, App Hosting > flossbox > Settings > Environment,"
echo "set NEXT_PUBLIC_API_URL to:"
echo "  $API_URL"
echo "------------------------------------------------------------------"
