"""Tests run the real app over HTTP against a throwaway database. No key is set, so no AI or Grafana call leaves."""

import os
import tempfile
import uuid
from pathlib import Path

_scratch = Path(tempfile.mkdtemp(prefix="cineops-test-"))
os.environ.update({
    # TEST_DATABASE_URL lets CI run the same tests on PostgreSQL.
    "DATABASE_URL": os.getenv("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{(_scratch / 'test.db').as_posix()}",
    "LOCAL_MEDIA_DIR": str(_scratch / "media"),
    "APP_URL": "http://localhost:3000", "ADMIN_EMAIL": "root@test.example", "ADMIN_PASSWORD": "root password 123",
    "MAX_VIDEO_MB": "1", "SESSION_SECRET": "test-only",
    # Empty, not unset: load_dotenv would fill unset names from a developer's .env.
    **dict.fromkeys(["GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GRAFANA_URL",
                     "GRAFANA_API_KEY", "GCS_BUCKET", "GCP_PROJECT_ID", "GOOGLE_CLOUD_PROJECT", "SMTP_HOST",
                     "SMTP_FROM", "SEED_DEMO", "GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET",
                     "PUBLIC_API_URL"], ""),
})
os.environ.pop("PUBLIC_API_URL")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import auth  # noqa: E402
from api.main import app  # noqa: E402

PASSWORD = "a long test password"
HEADERS = {"X-Requested-With": "test"}


@pytest.fixture(scope="session")
def server():
    with TestClient(app, headers=HEADERS) as client:
        app.state.test_portal = client.portal
        yield client


@pytest.fixture(autouse=True)
def reset_limits():
    for limit in (auth.login_failures, auth.reset_requests, auth.ai_requests):
        limit._hits.clear()


def new_client() -> TestClient:
    """Another browser, on the app's own event loop: PostgreSQL connections cannot cross loops."""
    client = TestClient(app, headers=HEADERS)
    client.portal = app.state.test_portal
    return client


@pytest.fixture
def run(server):
    """Run a coroutine function on the app's own event loop."""
    return server.portal.call


@pytest.fixture(scope="session")
def admin(server):
    client = new_client()
    reply = client.post("/auth/login", json={"email": "root@test.example", "password": "root password 123"})
    assert reply.status_code == 200, reply.text
    client.user = reply.json()["user"]
    return client


def add_user(admin, role: str) -> TestClient:
    """Create an account the way people do: an admin adds it, then the person opens their link."""
    email = f"{role}-{uuid.uuid4().hex[:8]}@test.example"
    user = admin.post("/users", json={"email": email, "display_name": role.title(), "role": role}).json()
    link = admin.post(f"/users/{user['id']}/invite").json()["link"]
    client = new_client()
    reply = client.post("/auth/set-password", json={"token": link.split("#")[1], "password": PASSWORD})
    assert reply.status_code == 200, reply.text
    client.user = reply.json()["user"]
    return client


@pytest.fixture(scope="session")
def people(admin):
    return {"admin": admin, **{r: add_user(admin, r) for r in ("safety_lead", "ad", "director", "sound", "actor")}}


@pytest.fixture
def production(admin):
    return admin.post("/productions", json={"name": f"Test {uuid.uuid4().hex[:6]}"}).json()


SAFE_FALL = {"stunt_type": "high_fall", "forecast_wind_kmh": 10, "stunt_coordinator_assigned": True,
             "medic_onset": True, "crew_signoffs": 2, "equipment_confirmed": ["crash_pad", "safety_harness"]}


@pytest.fixture
def make_scene(admin, production):
    def make(**fields):
        body = {"production_id": production["id"], "scene_number": f"SC-{uuid.uuid4().hex[:6]}", **fields}
        reply = admin.post("/scenes", json=body)
        assert reply.status_code == 201, reply.text
        return reply.json()
    return make
