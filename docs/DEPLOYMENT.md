# Deployment and operations

**A push to `main` deploys to production.** The pipeline runs all tests first, and `deploy_cloud_run.sh` stops before
changing anything if a setting below is missing.

## Before the first deploy of this version

The earlier version kept its data in a temporary file on Cloud Run, so there is no production data to move. In the Google
Cloud project:

1. Create a Cloud SQL PostgreSQL 17 instance with a database and a user. Turn on automated backups and point-in-time recovery.
2. Create a private Cloud Storage bucket.
3. In Secret Manager, create:
   - `DATABASE_URL`: `postgresql+asyncpg://USER:PASSWORD@/DATABASE?host=/cloudsql/PROJECT:REGION:INSTANCE`
   - `SESSION_SECRET`: long random text
   - `GEMINI_API_KEY` and `GRAFANA_API_KEY`, if used
4. Give the API's service account the roles Cloud SQL Client, Secret Manager Secret Accessor, and Storage Object Admin on
   the bucket. The account in `GCP_SA_KEY` also needs to read secret names.
5. In the GitHub repository, add these Actions **variables**: `APP_URL` (the website's address), `API_URL` (the API
   service's address), `CLOUD_SQL_INSTANCE` (`project:region:instance`) and `GCS_BUCKET`. The secrets `GCP_SA_KEY`,
   `GCP_PROJECT_ID` and `GCP_REGION` stay as they are.
6. After the deploy, create the first admin from a machine that can reach the database, with `DATABASE_URL` set:
   `python -m api.create_admin you@example.com`

Optional, set on the API service: Google sign-in (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, with redirect
address `APP_URL/backend/auth/google/callback`) and email (`SMTP_*`). `.env.example` describes every setting.

Do not set `SEED_DEMO` in production.

## Health and logs

- `/health/live`: the process is running. `/health/ready` and `/health`: the database answers too.
- Logs are one JSON object per line with `request_id`, which is also returned as `X-Request-Id`.
- Admin > Activity lists sign-ins, role changes, overrides and assistant actions. Admin > System tests the Gemini key.

## Rolling back

Send traffic to the previous Cloud Run revision:
`gcloud run services update-traffic cineops-guard-api --to-revisions REVISION=100`. Do the same for `cineops-guard-ui`.
The version from before this overhaul cannot use the new database, so rolling back that far also loses accounts.

## Backup and restore

Cloud SQL backups cover the database. Turn on object versioning for the bucket. To copy or rehearse by hand:

```bash
pg_dump -Fc "$PG_URL" > cineops.dump
createdb restored && pg_restore -d restored cineops.dump
```

For local SQLite, stop the API and copy `cineops.db` and `media/`. Do this before starting the new version on an existing
file, because it upgrades the file in place.

## Common problems

| What you see | Cause |
| --- | --- |
| "Cross-site request refused" | `APP_URL` does not match the address in the browser |
| "Gemini rejected this app's API key" | Replace the key, then test it in Admin > System |
| A job failed after a deploy | The restart ended it. Start it again |
| Locked out | `python -m api.create_admin you@example.com` |
