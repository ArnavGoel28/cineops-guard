# Architecture decisions

Written 2026-12-25, during the overhaul. Each entry gives the decision, the reason, and what it costs.

## 1. One API process
The data service (`mcp_server/`) runs inside the API's process and is called through `agent/mcp_client.py`. The separate
container and `MCP_SERVER_URL` are gone. They added a network hop and an unauthenticated port, and nothing else used them.
Sign-in code reads the database directly, so password data never passes through the client the AI tools use.

## 2. Safety is decided by plain code
`agent/agents/compliance_agent.py` compares facts with a rule. A missing fact, an unknown stunt type or a missing rule
blocks the scene. The record is saved before the result is returned. Facts are copied into each check, so a later edit
makes the approval outdated. Cost: old free-text stunt types stay blocked until someone classifies them.

## 3. The assistant proposes and people confirm
Its tools read data, or create a pending action. A separate endpoint runs that action after checking the person's role
again. Text in a script or scene cannot trigger a change, whatever it tells the model. Overrides are not offered at all.

## 4. AI failures are shown as failures
The earlier code filled gaps with invented transcripts, images and flags. Now a failed call returns an error, and null
means "not reviewed", which is different from "nothing found".

## 5. Server-side sessions and invite-only accounts
A random token in an HttpOnly cookie, stored only as a hash, lets sign-out and deactivation work at once. Passwords use
Argon2. Google sign-in works only for someone an admin has already added. Every changing request needs a custom header
and a matching origin.

## 6. Roles, with no per-production membership
`mcp_server/permissions.py` is the single list of who can do what, and the API enforces it. Everyone signed in can see
every production. Add membership before unrelated companies share one installation.

## 7. The website forwards API calls
The browser talks to one address, so the cookie stays first-party. Next.js rewrites copy bodies into memory and stop at
10 MB, so the two upload routes stream instead (`frontend/lib/forwardUpload.ts`). `proxy.ts` is not used, for the same reason.

## 8. Background jobs live in the API process
Status is saved in the database, and unfinished jobs are marked failed on restart. No queue was added, because the load
does not need one. Cost: one API instance only. Sign-in limits are in memory for the same reason. Move both to shared
storage before running a second instance.

## 9. Migrations run at startup
Alembic owns the schema and adopts a database from before migrations existed. Records are archived, not deleted, so
safety history survives.

## 10. The box-office page is labelled as a formula
It was described as a trained model with SHAP values. It was, and is, a formula with hand-picked weights.
