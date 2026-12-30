"""Sign-in, sessions and who may do what."""

import re
from datetime import timedelta

import pytest
from fastapi.routing import APIRoute
from starlette.websockets import WebSocketDisconnect

from api import auth
from api.main import app
from mcp_server.database import AsyncSessionLocal, AuthSession, AuthToken, User, utcnow
from tests.conftest import PASSWORD, add_user, new_client

PUBLIC = {"/health", "/health/live", "/health/ready", "/auth/config", "/auth/login", "/auth/logout",
          "/auth/google/login", "/auth/google/callback", "/auth/forgot-password", "/auth/set-password"}


def _routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def test_every_other_route_needs_a_session(server):
    client, checked = new_client(), 0
    for method, path in _routes():
        if path in PUBLIC:
            continue
        reply = client.request(method, re.sub(r"{[^}]+}", "x", path), json={})
        assert reply.status_code == 401, f"{method} {path} gave {reply.status_code}"
        checked += 1
    assert checked > 45


@pytest.mark.parametrize("method, path, body, allowed", [
    ("GET", "/users", None, {"admin"}),
    ("POST", "/users", {}, {"admin"}),
    ("POST", "/users/x/invite", None, {"admin"}),
    ("GET", "/audit-events", None, {"admin"}),
    ("GET", "/api/test-gemini", None, {"admin"}),
    ("PUT", "/safety-rules/none", {}, {"admin"}),
    ("DELETE", "/safety-rules/x", None, {"admin"}),
    ("POST", "/compliance-checks/x/override", {"reason": "a long enough reason"}, {"admin", "safety_lead"}),
    ("POST", "/scenes", {}, {"admin", "safety_lead", "ad"}),
    ("PUT", "/scenes/x", {}, {"admin", "safety_lead", "ad"}),
    ("DELETE", "/scenes/x", None, {"admin", "safety_lead", "ad"}),
    ("POST", "/check/x", None, {"admin", "safety_lead", "ad", "director"}),
    ("POST", "/run-all-checks?production_id=x", None, {"admin", "safety_lead", "ad", "director"}),
    ("POST", "/generate/music", {}, {"admin", "ad", "director", "sound"}),
    ("POST", "/media-assets/x/approve", None, {"admin", "director", "sound"}),
    ("POST", "/scenes/batch", {}, {"admin", "ad", "director"}),
    ("POST", "/productions", {}, {"admin", "ad", "director"}),
])
def test_role_matrix(people, method, path, body, allowed):
    for role, client in people.items():
        status = client.request(method, path, json=body).status_code
        assert (status != 403) == (role in allowed), f"{role} {method} {path}: {status}"
        assert status < 500


def test_login_failures_look_the_same_and_are_limited(server, people):
    client, email = new_client(), people["actor"].user["email"]
    wrong = client.post("/auth/login", json={"email": email, "password": "nope"})
    unknown = client.post("/auth/login", json={"email": "nobody@test.example", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    for _ in range(7):
        client.post("/auth/login", json={"email": email.upper(), "password": "nope"})
    limited = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


def test_cookie_and_stored_secrets(admin, run):
    client = add_user(admin, "actor")
    reply = client.post("/auth/login", json={"email": client.user["email"], "password": PASSWORD})
    cookie = reply.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "password_hash" not in reply.text

    async def stored():
        async with AsyncSessionLocal() as db:
            user = await db.get(User, client.user["id"])
            return user.password_hash, await db.get(AuthSession, client.cookies[auth.COOKIE])
    password_hash, raw_session = run(stored)
    assert password_hash.startswith("$argon2id$") and raw_session is None  # only the token's hash is stored


def test_logout_ends_the_session_on_the_server(admin):
    client = add_user(admin, "actor")
    token = client.cookies[auth.COOKIE]
    assert client.post("/auth/logout").status_code == 204
    assert new_client().get("/auth/me", cookies={auth.COOKIE: token}).status_code == 401


@pytest.mark.parametrize("column, age", [("expires_at", timedelta(seconds=1)), ("last_seen_at", timedelta(hours=25))])
def test_sessions_expire(admin, run, column, age):
    client = add_user(admin, "actor")

    async def backdate():
        async with AsyncSessionLocal() as db:
            row = await db.get(AuthSession, auth._digest(client.cookies[auth.COOKIE]))
            setattr(row, column, utcnow() - age)
            await db.commit()
    run(backdate)
    assert client.get("/auth/me").status_code == 401


def test_invite_link_works_once_and_expires(admin, run):
    user = admin.post("/users", json={"email": "once@test.example", "display_name": "Once"}).json()
    token = admin.post(f"/users/{user['id']}/invite").json()["link"].split("#")[1]
    client = new_client()
    assert client.post("/auth/set-password", json={"token": token, "password": "short"}).status_code == 422
    assert client.post("/auth/set-password", json={"token": token, "password": PASSWORD}).status_code == 200
    assert client.post("/auth/set-password", json={"token": token, "password": PASSWORD}).status_code == 400

    token = admin.post(f"/users/{user['id']}/invite").json()["link"].split("#")[1]

    async def expire():
        async with AsyncSessionLocal() as db:
            (await db.get(AuthToken, auth._digest(token))).expires_at = utcnow() - timedelta(seconds=1)
            await db.commit()
    run(expire)
    assert client.post("/auth/set-password", json={"token": token, "password": PASSWORD}).status_code == 400


def test_password_change_signs_out_other_devices(admin):
    first = add_user(admin, "actor")
    second = new_client()
    second.post("/auth/login", json={"email": first.user["email"], "password": PASSWORD})
    assert len(first.get("/auth/sessions").json()) == 2
    bad = first.post("/auth/password", json={"current_password": "wrong", "new_password": "another long one"})
    assert bad.status_code == 400
    ok = first.post("/auth/password", json={"current_password": PASSWORD, "new_password": "another long one"})
    assert ok.status_code == 200
    assert first.get("/auth/me").status_code == 200 and second.get("/auth/me").status_code == 401


def test_reset_email(admin, monkeypatch):
    import time

    client, sent = add_user(admin, "actor"), []
    monkeypatch.setenv("SMTP_HOST", "mail.test")
    monkeypatch.setenv("SMTP_FROM", "noreply@test.example")
    monkeypatch.setattr(auth, "_send_email", lambda to, subject, body: sent.append((to, body)))
    known = client.post("/auth/forgot-password", json={"email": client.user["email"]})
    unknown = client.post("/auth/forgot-password", json={"email": "nobody@test.example"})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    for _ in range(50):
        if sent:
            break
        time.sleep(0.05)
    assert [to for to, _ in sent] == [client.user["email"]]
    token = re.search(r"#(\S+)", sent[0][1]).group(1)
    reply = new_client().post("/auth/set-password", json={"token": token, "password": "a brand new password"})
    assert reply.status_code == 200 and reply.json()["user"]["email_verified_at"]
    assert client.get("/auth/me").status_code == 401


def test_role_change_and_deactivation_apply_at_once(admin):
    client = add_user(admin, "safety_lead")
    admin.put(f"/users/{client.user['id']}", json={"role": "actor"})
    assert client.post("/scenes", json={}).status_code == 403
    admin.delete(f"/users/{client.user['id']}")
    assert client.get("/auth/me").status_code == 401
    login = {"email": client.user["email"], "password": PASSWORD}
    assert new_client().post("/auth/login", json=login).status_code == 401


def test_the_last_admin_cannot_be_removed(admin):
    assert admin.delete(f"/users/{admin.user['id']}").status_code == 409
    assert admin.put(f"/users/{admin.user['id']}", json={"role": "actor"}).status_code == 409


def test_cross_site_requests_are_refused(admin):
    url, body = "/productions", {"name": "x"}
    assert admin.post(url, json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    bare = new_client()
    del bare.headers["X-Requested-With"]
    assert bare.post(url, json=body, cookies=dict(admin.cookies)).status_code == 403
    preflight = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    assert "access-control-allow-origin" not in admin.options(url, headers=preflight).headers
    assert admin.post(url, json=body, headers={"Origin": "http://localhost:3000"}).status_code == 201


def test_google_links_only_verified_existing_accounts(admin, run):
    client = add_user(admin, "actor")
    email = client.user["email"]

    def link(**claims):
        return run(auth.link_google_account, claims)
    assert link(sub="g1", email=email, email_verified=False) is None
    assert link(sub="g1", email="stranger@test.example", email_verified=True) is None
    assert link(sub="g1", email=email.upper(), email_verified=True).id == client.user["id"]
    assert link(sub="g1", email="renamed@gmail.example", email_verified=True).id == client.user["id"]
    assert link(sub="g2", email=email, email_verified=True) is None  # someone else's Google account
    admin.delete(f"/users/{client.user['id']}")
    assert link(sub="g1", email=email, email_verified=True) is None
    assert new_client().get("/auth/google/login").status_code == 404  # not configured


def test_only_the_owner_or_an_admin_manages_a_production(people):
    production = people["director"].post("/productions", json={"name": "Mine"}).json()
    assert production["owner_id"] == people["director"].user["id"]
    url = f"/productions/{production['id']}"
    assert people["ad"].put(url, json={"name": "Taken"}).status_code == 403
    assert people["ad"].delete(url).status_code == 403
    assert people["director"].put(url, json={"name": "Still mine"}).status_code == 200
    assert people["admin"].delete(url).status_code == 200


def test_actors_see_only_their_own_rehearsals(admin, people, make_scene):
    scene, other = make_scene(), add_user(admin, "actor")
    mine = people["actor"].post("/rehearsal-sessions", json={"scene_id": scene["id"]}).json()
    assert mine["actor_id"] == people["actor"].user["id"]
    assert other.get("/rehearsal-sessions", params={"actor_id": mine["actor_id"]}).json() == []
    assert mine["id"] in [s["id"] for s in people["director"].get("/rehearsal-sessions").json()]

    url = f"/ws/rehearsal/{mine['id']}?actor_character=RAVI"
    for client, headers, code in ((new_client(), {}, 4401), (other, {}, 4404),
                                  (people["actor"], {"Origin": "https://evil.example"}, 4401)):
        with pytest.raises(WebSocketDisconnect) as closed, client.websocket_connect(url, headers=headers):
            pass
        assert closed.value.code == code
    with people["actor"].websocket_connect(url) as socket:
        assert "no Gemini API key" in socket.receive_json()["message"]


def test_sensitive_changes_are_audited(admin):
    admin.put("/safety-rules/none", json={"max_wind_speed_kmh": 101})
    event = admin.get("/audit-events").json()[0]
    assert event["action"] == "rule_changed" and event["user_name"] == admin.user["display_name"]
    assert (event["detail"]["before"]["max_wind_speed_kmh"], event["detail"]["after"]["max_wind_speed_kmh"]) == (100, 101)
    admin.put("/safety-rules/none", json={"max_wind_speed_kmh": 100})


def test_routes_are_declared_once():
    seen = [(m, r.path) for r in app.routes if isinstance(r, APIRoute) for m in r.methods]
    assert len(seen) == len(set(seen))
