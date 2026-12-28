#!/usr/bin/env bash
# Switch the AI redraw (Unlimited-SVG) for the Vectorize Artwork Upgrade on or off.
#
#   bash deploy/google/vectorizer.sh on      build and start the GPU service, point the worker at it
#   bash deploy/google/vectorizer.sh off     point the worker away and delete the GPU service
#   bash deploy/google/vectorizer.sh status  is it on, and what is it set to
#   bash deploy/google/vectorizer.sh test    send it one picture and time the answer (wakes the GPU)
#   bash deploy/google/vectorizer.sh share PROJECT REGION SERVICE
#       let a Cloud Run service of another Google project use it too, and point that service at it
#   bash deploy/google/vectorizer.sh unshare PROJECT REGION SERVICE
#
# Run from the repository root in Google Cloud Shell, after setup.sh.
#
# THIS COSTS MONEY while a picture is being redrawn and for up to 10 minutes
# after the last one (Google keeps an idle GPU that long before it sleeps):
# about $1.05 an hour in us-central1 (NVIDIA L4 $0.67 + 4 CPUs $0.26 + 16 GB
# $0.12, December 2026 prices). Asleep it costs nothing but about $1 a month to
# store the image. It never runs for uploads without the upgrade ticked.
set -euo pipefail

ACTION="${1:-status}"
[ -f deploy/google/project.env ] && . deploy/google/project.env
PROJECT_ID="${PROJECT_ID:-${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}}"
REGION="${REGION:-us-central1}"
[ -n "$PROJECT_ID" ] || { echo "Set the project first: gcloud config set project YOUR-PROJECT-ID"; exit 1; }
gcloud config set project "$PROJECT_ID" >/dev/null

SERVICE=flossbox-vectorizer
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/flossbox/vectorizer:latest"
RUN_SA="flossbox-run@$PROJECT_ID.iam.gserviceaccount.com"
# The model's own code runs in this service, so it gets an account that can
# reach nothing: no database, no files, no secrets.
VEC_SA_NAME=flossbox-vectorizer
VEC_SA="$VEC_SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"

url() { gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)' 2>/dev/null || true; }

# The Google account another project's Cloud Run service runs as, as an IAM member.
caller() {
  local account
  account="$(gcloud run services describe "$3" --project "$1" --region "$2" --format='value(spec.template.spec.serviceAccountName)')"
  [ -n "$account" ] || account="$(gcloud projects describe "$1" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"
  echo "serviceAccount:$account"
}

case "$ACTION" in
  status)
    URL="$(url)"
    if [ -z "$URL" ]; then echo "AI redraw is OFF (no $SERVICE service)."; exit 0; fi
    echo "GPU service: $URL"
    echo "Worker setting: $(gcloud run services describe flossbox-worker --region "$REGION" \
      --format='value(spec.template.spec.containers[0].env)' | tr ';' '\n' | grep VECTORIZER_URL || echo 'VECTORIZER_URL not set (redraw not used)')"
    ;;

  on)
    echo "This starts a paid GPU service: about \$1.05 an hour while it is awake (it sleeps when idle)."
    read -r -p "Type yes to go on: " answer
    [ "$answer" = "yes" ] || { echo "Nothing changed."; exit 0; }

    gcloud iam service-accounts describe "$VEC_SA" >/dev/null 2>&1 \
      || gcloud iam service-accounts create "$VEC_SA_NAME" --display-name "Unlimited-SVG redraw (no access)"

    echo "==> Building the image (about 20 minutes: PyTorch and 6.7 GB of model weights)"
    gcloud builds submit --config deploy/google/cloudbuild-vectorizer.yaml --region "$REGION" \
      --gcs-source-staging-dir "gs://$PROJECT_ID-flossbox-build/source" \
      --service-account "projects/$PROJECT_ID/serviceAccounts/flossbox-build@$PROJECT_ID.iam.gserviceaccount.com" .

    echo "==> Starting the GPU service (private, one picture at a time, sleeps when idle)"
    gcloud run deploy "$SERVICE" \
      --image "$IMAGE" --region "$REGION" --service-account "$VEC_SA" \
      --no-allow-unauthenticated --port 8080 \
      --gpu 1 --gpu-type nvidia-l4 --no-gpu-zonal-redundancy \
      --cpu 4 --memory 16Gi --no-cpu-throttling \
      --concurrency 1 --timeout 600 \
      --min-instances 0 --max-instances 1 \
      --quiet
    gcloud run services add-iam-policy-binding "$SERVICE" --region "$REGION" \
      --member "serviceAccount:$RUN_SA" --role roles/run.invoker --quiet >/dev/null
    URL="$(url)"

    echo "==> Pointing the stitch worker at it"
    gcloud run services update flossbox-worker --region "$REGION" --quiet \
      --update-env-vars "VECTORIZER_URL=$URL" >/dev/null
    echo
    echo "AI redraw is ON: $URL"
    echo "Try it: upload a JPG or PNG on the site with the Vectorize Artwork Upgrade ticked."
    echo "The first one after a quiet spell waits a minute or two for the GPU to wake."
    echo "Turn it off again with: bash deploy/google/vectorizer.sh off"
    ;;

  test)
    URL="$(url)"
    [ -n "$URL" ] || { echo "AI redraw is OFF: nothing to test."; exit 1; }
    PICTURE="${2:-api/scripts/samples/redraw.jpg}"
    echo "Sending $PICTURE. A sleeping GPU takes a minute or two to wake."
    # The owner's own sign-in; Google accepts it for a private service of a project they own.
    code="$(curl -sS -o redraw-test.json -w '%{http_code}' --max-time 590 -X POST --data-binary "@$PICTURE" \
      -H "Authorization: Bearer $(gcloud auth print-identity-token)" -H "Content-Type: application/octet-stream" "$URL/vectorize")"
    if [ "$code" != 200 ]; then echo "It answered $code:"; head -c 600 redraw-test.json; echo; exit 1; fi
    python3 - <<'PY'
import json
got = json.load(open("redraw-test.json"))
open("redraw-test.svg", "w").write(got["svg"])
print(f"It drew {got['tokens']} tokens in {got['seconds']} s. The drawing is in redraw-test.svg.")
PY
    ;;

  share|unshare)
    [ $# -eq 4 ] || { echo "Usage: bash deploy/google/vectorizer.sh $ACTION PROJECT REGION SERVICE"; exit 1; }
    URL="$(url)"
    if [ "$ACTION" = share ]; then
      [ -n "$URL" ] || { echo "AI redraw is OFF. Turn it on first."; exit 1; }
      MEMBER="$(caller "$2" "$3" "$4")"
      gcloud run services add-iam-policy-binding "$SERVICE" --region "$REGION" \
        --member "$MEMBER" --role roles/run.invoker --quiet >/dev/null
      gcloud run services update "$4" --project "$2" --region "$3" --quiet \
        --update-env-vars "VECTORIZER_URL=$URL" >/dev/null
      echo "$4 (project $2) can now use the AI redraw. It pays nothing: the GPU is billed to $PROJECT_ID."
    else
      gcloud run services update "$4" --project "$2" --region "$3" --quiet \
        --remove-env-vars VECTORIZER_URL >/dev/null
      if [ -n "$URL" ]; then
        gcloud run services remove-iam-policy-binding "$SERVICE" --region "$REGION" \
          --member "$(caller "$2" "$3" "$4")" --role roles/run.invoker --quiet >/dev/null || true
      fi
      echo "$4 (project $2) no longer uses the AI redraw."
    fi
    ;;

  off)
    gcloud run services update flossbox-worker --region "$REGION" --quiet \
      --remove-env-vars VECTORIZER_URL >/dev/null
    if [ -n "$(url)" ]; then
      gcloud run services delete "$SERVICE" --region "$REGION" --quiet
    fi
    echo "A service it was shared with goes on without it; run 'share' again after the next 'on'."
    echo "AI redraw is OFF. The upgrade uses the cleaner trace settings, as before."
    echo "The image is still stored (about \$1 a month). To remove it too:"
    echo "  gcloud artifacts docker images delete $IMAGE --delete-tags --quiet"
    ;;

  *) echo "Usage: bash deploy/google/vectorizer.sh on|off|status|test|share|unshare"; exit 1 ;;
esac
