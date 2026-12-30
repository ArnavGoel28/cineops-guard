# Dependency audit

Method: every import in `api`, `agent`, `mcp_server`, `db`, `tests` and `frontend` against the manifests.

| Package | Used? | Decision |
|---|---|---|
| fastapi, uvicorn, pydantic, httpx, python-multipart, python-dotenv | Yes | Keep |
| websockets | Through uvicorn | Keep |
| sqlalchemy, aiosqlite, asyncpg | Yes | Keep |
| google-adk, google-genai | Yes | Keep |
| google-cloud-storage | Only when `GCS_BUCKET` is set | Keep |
| google-cloud-secret-manager | Imported, **missing** from the manifest | Add |
| pypdf, requests | Yes | Keep |
| pillow | Placeholder drawings only | Remove with them |
| pandas, scikit-learn, lightgbm, numpy | No imports | Remove |
| google-cloud-bigquery(-storage) | No imports | Remove |
| google-cloud-aiplatform[...] | Agent Engine script only | Move to an optional install |
| psycopg2-binary | No imports | Remove |
| **New:** argon2-cffi | Password hashing | Established library; avoids home-made hashing |
| **New:** authlib, itsdangerous | Google sign-in (OIDC) | Avoids home-made token checks |
| **New:** alembic | Schema migrations | Replaces swallowed `ALTER TABLE` |
| **New (dev):** pytest | Tests | |
| frontend: date-fns, recharts | No imports | Remove |

Python requirements had no upper bounds, so two builds of one commit could differ.
