# Existing architecture (before the overhaul, commit 4b7f142)

```mermaid
flowchart LR
  B[Browser: Next.js] -->|cross-origin fetch, no auth| G[api/main.py gateway :8080]
  B -->|WebSocket, no auth| G
  G -->|httpx over ASGI, or HTTP to :8000| D[mcp_server/main.py data service]
  G --> A[ADK director + 6 sub-agents]
  A --> D
  A --> M[Gemini / Imagen / Lyria / TTS / Live]
  G -.->|scene text| P[image.pollinations.ai]
  A --> F[Grafana annotations]
  D --> S[(SQLite, or Postgres)]
  G --> L[./media on local disk]
```

- "MCP server" is a REST service, not an implementation of the Model Context Protocol.
- In production both Python apps run in one Cloud Run container, with SQLite in `/tmp`: **every restart
  loses all data**, and startup recreates a demo production with pre-written results.
- Background jobs live in a Python dict in one process.
- A push to `main` builds and deploys to production. Tests do not run in CI.

## Baseline measurements

Local Windows machine, scratch SQLite, 206 scenes, sequential requests, n=60 per endpoint, model and
Grafana keys blank.

| Request | p50 ms | p95 ms | p99 ms |
|---|---|---|---|
| GET /scenes (206 rows) | 395.6 | 441.3 | 482.8 |
| GET /scenes/{id} | 6.3 | 8.2 | 11.3 |
| GET /productions | 5.2 | 6.1 | 6.3 |
| GET /compliance-history | 8.0 | 10.4 | 11.2 |
| POST /check/{id} | 25.4 | 29.5 | 38.3 |

Startup 7.8 s; resident memory 150 MB; client JavaScript 794 KB uncompressed; ESLint 29 errors and
41 warnings. AI latency and token use were not measured, because that spends the owner's quota.
