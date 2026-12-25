#!/usr/bin/env bash
# Builds both images and deploys them to Cloud Run. docs/DEPLOYMENT.md explains the one-time setup.
# It stops before changing anything when a required setting or secret is missing.
set -euo pipefail

: "${GCP_PROJECT_ID:?Set GCP_PROJECT_ID}"
: "${APP_URL:?Set APP_URL to the public address of the website, such as https://cineops.example}"
: "${API_URL:?Set API_URL to the address of the API service}"
: "${CLOUD_SQL_INSTANCE:?Set CLOUD_SQL_INSTANCE to project:region:instance}"
: "${GCS_BUCKET:?Set GCS_BUCKET, because files on a Cloud Run disk are lost on every restart}"
REGION="${GCP_REGION:-us-central1}"
TAG="${TAG:-$(git rev-parse HEAD)}"
API_IMAGE="gcr.io/${GCP_PROJECT_ID}/cineops-guard-api:${TAG}"
WEB_IMAGE="gcr.io/${GCP_PROJECT_ID}/cineops-guard-ui:${TAG}"

for secret in DATABASE_URL SESSION_SECRET; do
  gcloud secrets describe "$secret" --project "$GCP_PROJECT_ID" >/dev/null || {
    echo "Cannot read the secret ${secret} in Secret Manager. Nothing was deployed." >&2
    exit 1
  }
done

docker build -t "$API_IMAGE" .
docker build -t "$WEB_IMAGE" --build-arg API_URL="$API_URL" frontend
docker push "$API_IMAGE"
docker push "$WEB_IMAGE"

# One instance: sign-in limits and running jobs live in memory. CPU stays on because jobs outlast their request.
# "update" keeps settings made elsewhere, such as the Gemini and Grafana keys.
gcloud run deploy cineops-guard-api --image "$API_IMAGE" --region "$REGION" --project "$GCP_PROJECT_ID" \
  --allow-unauthenticated --memory 2Gi --cpu 2 --timeout 900 --cpu-boost \
  --min-instances 1 --max-instances 1 --no-cpu-throttling \
  --add-cloudsql-instances "$CLOUD_SQL_INSTANCE" \
  --update-env-vars "APP_URL=${APP_URL},GCS_BUCKET=${GCS_BUCKET},GCP_PROJECT_ID=${GCP_PROJECT_ID}" \
  --update-secrets "DATABASE_URL=DATABASE_URL:latest,SESSION_SECRET=SESSION_SECRET:latest"

gcloud run deploy cineops-guard-ui --image "$WEB_IMAGE" --region "$REGION" --project "$GCP_PROJECT_ID" \
  --allow-unauthenticated --memory 1Gi --cpu 1 --timeout 900
