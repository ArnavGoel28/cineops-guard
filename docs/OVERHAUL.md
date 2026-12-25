# The overhaul: what changed and what is unresolved

Finished 2026-12-25. The state before it is in [audit/](audit/).

## What changed

- **Safety.** Missing wind data no longer counts as calm, script import no longer marks the medic and coordinator as
  confirmed, and checks can no longer land on the wrong scene.
- **Accounts.** Every endpoint except sign-in, password reset and health needs a session. Before, anyone could override a block.
- **AI.** Invented results are gone. Scene text is no longer sent to an undisclosed image service.
- **Assistant.** Streaming chat with saved history, read-only lookups, and actions that need confirmation.
- **Website.** Rebuilt on one design system, with light and dark themes and phone layouts. It borrows the documents a crew already reads:
  a call sheet, a stripboard with the standard day and night colours, a slate per scene and screenplay pages. Colours are set at the top of
  `frontend/app/globals.css`.
- **Operations.** Migrations, saved jobs, structured logs, health checks, tests in the pipeline, non-root containers.

No endpoint was removed. Differences for other clients:
- They need a session cookie and the `X-Requested-With` header on every changing request.
- `DELETE` archives productions and scenes, and deactivates users.
- Uploads, storyboards and music return a job to follow at `/jobs/{id}`. Dialogue reads answer directly.
- Files under `/media` need a session.

## Migrations

`0001` adopts the old schema. `0002` adds accounts, sessions, audit events, jobs, the assistant, archiving and indexes.
Tried on a copy of the local database: every row was kept, and running it twice changed nothing.

## Measurements

Same computer, same 206-scene database, 60 requests each, median ms:

| Request | Before | After |
| --- | --- | --- |
| Scene list | 395.6 | 46.2 |
| One scene | 6.3 | 12.6 |
| Productions | 5.2 | 7.9 |
| Safety check | 25.4 | 29.8 |
| Check history, one scene | 6.6 | 15.3 |

The scene list ran an extra query for every scene and no longer does. Everything else is 1 to 9 ms slower, because each
request now looks up the session. API startup went from 7.8 s (one run) to about 3.8 s (median of three). Total website
JavaScript is about the same: 794 KB before, 786 KB after, uncompressed. Main content appears in 0.1 to 0.3 s locally.
Page speed was not measured before the overhaul, and nothing was measured on Cloud Run.

## What was tested

92 API tests pass on SQLite and on PostgreSQL 17. Eight browser journeys pass on desktop and phone sizes, including
automated accessibility rules on every screen in both themes. The containers were run together with a 60 MB upload, a
WebSocket, a clean shutdown and a database backup and restore.

## Unresolved

1. **No successful AI call has been tested.** Google rejects the local Gemini key because its service account is deleted
   or disabled. Script intake, dailies review, storyboards, music, dialogue, live rehearsal and assistant answers have
   only been tested up to the point where the key is refused. The assistant's plumbing was tested with a scripted model.
2. **Model names are unconfirmed** for the same reason. Each can be changed in settings.
3. **Videos over 32 MB cannot be uploaded on Cloud Run**, which
   [limits HTTP/1 requests to 32 MiB](https://docs.cloud.google.com/run/quotas). The fix is uploading straight to the
   bucket with a signed address.
4. **Not tested against the real service:** Google sign-in, email sending, Cloud Storage, a successful Grafana push, and
   the deploy pipeline. The microphone path in rehearsal needs a working key and a person to try it.
5. Files served from Cloud Storage cannot be skipped through, because byte ranges are not supported there. Local files work.
6. One API instance only (decision 8), and everyone signed in sees every production (decision 6).
7. Older scenes with free-text stunt types stay blocked until someone picks a type.
8. Some old actor profiles point to scenes that no longer exist. They were left in the database.
9. Accessibility was checked by automated rules, not with a screen reader.
