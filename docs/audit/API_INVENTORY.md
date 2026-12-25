# API inventory

Every gateway endpoint at commit 4b7f142: who calls it, its state, and the decision. "UI" is the web
app. **No endpoint had authentication**; every row except `/health` therefore also gains sign-in and a
role check. Current contracts are in `/docs` (OpenAPI) and permissions in `api/permissions.py`.

| Endpoint | Callers | Status before | Decision |
|---|---|---|---|
| GET /health | Ops | Working | Keep; add `/health/live` and `/health/ready` |
| GET /api/test-gemini | None | Security-sensitive | Keep, admin only, no key details |
| GET /grafana/stats | `getGrafanaStats` (unused by pages) | Working | Keep; the dashboard now uses it |
| POST /check/{scene_id} | UI, README curl | Working, wrong-scene risk | Exact id, or scene number within a production |
| POST /run-all-checks | UI | Working, wrong-scene risk | Check by id; skip archived scenes |
| POST /ask | UI | Security-sensitive | Keep; now the guarded assistant |
| GET/POST /productions | UI | Working | Typed bodies |
| PUT/DELETE /productions/{id} | UI | Broken audit trail | Delete archives |
| GET /scenes | UI, agents | Broken filter, slow | One query; `status` works |
| GET/PUT/DELETE /scenes/{id} | UI, agents | Working; delete erased audit | Delete archives |
| POST /scenes, /scenes/batch | UI | Batch invented safety facts | Unknown means not confirmed |
| POST /scripts, GET /scripts/{id} | UI | Working | Keep |
| GET /scripts/{id}/status | Documented only | Missing | Not added; `/scripts/{id}` returns status |
| POST /scripts/{id}/upload | UI | Unsafe upload | Type, size and name checks; extraction errors reported |
| GET /compliance-history | UI, agents | Fuzzy scene match | Exact match |
| POST /compliance-checks/{id}/override | UI | Security-sensitive | User from the session; reason required; latest check only |
| POST /generate/storyboard, /music | UI | Partial (placeholders) | Real output or a clear failure |
| POST /generate/dialogue-read | None in UI | Partial | Keep; one voice per character |
| GET /jobs, /jobs/{id} | UI polls one | Working | Owner or admin only |
| GET /media-assets | UI | Working | Keep |
| POST /media-assets/{id}/approve | UI | Client chose the approver | User from the session |
| GET /actor-profiles | UI | Working | Keep |
| GET/POST /rehearsal-sessions | UI | Client chose the actor | User from the session; actors see their own |
| WS /ws/rehearsal/{id} | UI | Broken | Session owner only; PCM audio both ways |
| POST /dailies/upload | UI | Fake samples attached | Real analysis or a clear failure |
| GET /dailies | UI | Broken media links | Keep; links fixed |
| POST /dailies/{id}/generate-vfx | `generateDailiesVFX` (unused by pages) | Partial | Imagen only; no third party |
| POST /dailies/{id}/generate-score | `generateDailiesScore` (unused by pages) | Fake | Uses the real music path |
| GET/POST/PUT/DELETE /safety-rules | UI | Security-sensitive | Writes admin only; PUT no longer creates |
| GET/POST/PUT/DELETE /users | UI | Security-sensitive | Admin only; delete deactivates |
| POST /analytics/predict-roi | UI | Misleading labels | Kept as an "estimate"; false claims removed |
| GET /media/* | UI | Public | Signed-in users only |

The internal data service (`mcp_server`) had 33 matching routes, plus `/script-text/{id}` (no callers).
It is now reached only in-process and has no network port of its own.
