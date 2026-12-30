# CineOps Guard

CineOps Guard checks every scene on a shooting schedule against written safety rules, and says exactly what is missing
before a stunt can go ahead. It also breaks scripts into scenes, reviews dailies, runs lines with actors, makes
storyboards and reference audio, and answers questions about the production.

Built for Agentic Cinema: The Blockbuster Hackathon (Grafana Labs partner track).

## How a scene is cleared

A check compares the scene's recorded facts with the rule for its stunt type: coordinator, medic, wind, crew sign-offs
and equipment. It is plain code with no AI in it. A blank fact counts as a problem. An approval lapses when the scene or
its rule changes. A safety lead or admin can override a block with a written reason, which stays on the record.

AI never clears a scene. The assistant can look things up and suggest an action, and a person confirms it.

## Run it

You need Python 3.11 or later and Node 24.

```bash
python -m venv venv
venv\Scripts\activate                  # macOS or Linux: source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                   # then set ADMIN_EMAIL and ADMIN_PASSWORD
uvicorn api.main:app --port 8080
```

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. For a sample production with one account per role, set `SEED_DEMO=true` and `DEMO_PASSWORD`
in `.env`.

With Docker, `docker compose up --build` runs everything on PostgreSQL, as in production.

## Test it

```bash
python -m pytest                       # API, permissions, safety rules, migrations
cd frontend && npm run e2e             # browser journeys and accessibility, on a throwaway database
```

The browser tests use your installed Chrome. Set `TEST_DATABASE_URL` to run the API tests on PostgreSQL.

## Where things are

| Folder | What it holds |
| --- | --- |
| `api/` | Public API: sign-in, permissions, uploads, background jobs, assistant endpoints |
| `mcp_server/` | Data service, called inside the API's process, and the permission matrix |
| `agent/` | Safety check, Gemini calls, assistant tools, Grafana client |
| `db/` | Migrations and sample data |
| `frontend/` | Next.js website |

- [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md)
- [Deployment and operations](docs/DEPLOYMENT.md)
- [What changed in the overhaul, and what is unresolved](docs/OVERHAUL.md)
- [State of the project before the overhaul](docs/audit/)

The other files in `docs/` are the original plans and may not match the code.

## License

MIT. See [LICENSE](LICENSE).
