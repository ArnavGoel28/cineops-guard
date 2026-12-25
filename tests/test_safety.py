"""The safety gate. A wrong "approved" here is the worst thing this product can do."""

import pytest

from agent import grafana_client
from agent.agents.compliance_agent import find_violations
from mcp_server.main import app as data_service
from tests.conftest import SAFE_FALL

RULE = {"stunt_type": "high_fall", "requires_stunt_coordinator": True, "requires_medic_onset": True,
        "max_wind_speed_kmh": 25, "min_crew_signoffs": 2, "required_equipment": ["crash_pad", "safety_harness"]}


def test_every_requirement_met():
    assert find_violations(SAFE_FALL, RULE) == []


@pytest.mark.parametrize("change, expected", [
    ({"stunt_coordinator_assigned": False}, "coordinator"),
    ({"stunt_coordinator_assigned": None}, "coordinator"),
    ({"medic_onset": False}, "medic"),
    ({"forecast_wind_kmh": 25.1}, "exceeds"),
    ({"forecast_wind_kmh": None}, "No wind forecast"),
    ({"crew_signoffs": 1}, "1 of 2"),
    ({"crew_signoffs": None}, "0 of 2"),
    ({"equipment_confirmed": ["crash_pad"]}, "safety_harness"),
    ({"equipment_confirmed": None}, "crash_pad, safety_harness"),
])
def test_each_gap_blocks(change, expected):
    violations = find_violations({**SAFE_FALL, **change}, RULE)
    assert len(violations) == 1 and expected in violations[0]


def test_limits_are_inclusive_and_unknown_types_block():
    assert find_violations({**SAFE_FALL, "forecast_wind_kmh": 25}, RULE) == []
    assert "No safety rule" in find_violations({**SAFE_FALL, "stunt_type": "wing_walk"}, None)[0]


def test_new_scene_is_never_presumed_safe(admin, make_scene):
    scene = make_scene()
    assert scene["stunt_type"] == "unclassified" and scene["latest_compliance_status"] is None
    assert admin.post(f"/check/{scene['id']}").json()["status"] == "blocked"


def test_approval_lapses_when_the_facts_change(admin, make_scene):
    scene = make_scene(**SAFE_FALL)
    assert admin.post(f"/check/{scene['id']}").json()["status"] == "approved"
    url = f"/scenes/{scene['id']}"
    assert admin.get(url).json()["latest_compliance_status"] == "approved"

    renamed = admin.put(url, json={"header": "EXT. ROOF - DAY"}).json()
    assert renamed["latest_compliance_status"] == "approved"  # not a safety fact

    changed = admin.put(url, json={"forecast_wind_kmh": 60}).json()
    assert changed["latest_compliance_status"] is None and changed["check_outdated"] is True
    assert admin.post(f"/check/{scene['id']}").json()["status"] == "blocked"


def test_approval_lapses_when_the_rule_changes(admin, make_scene):
    admin.post("/safety-rules", json={"stunt_type": "wire_work", "min_crew_signoffs": 1, "max_wind_speed_kmh": 30})
    scene = make_scene(**{**SAFE_FALL, "stunt_type": "wire_work"})
    assert admin.post(f"/check/{scene['id']}").json()["status"] == "approved"
    admin.put("/safety-rules/wire_work", json={"min_crew_signoffs": 5})
    assert admin.get(f"/scenes/{scene['id']}").json()["latest_compliance_status"] is None
    # A partial change must not reset the rest of the rule.
    rule = next(r for r in admin.get("/safety-rules").json() if r["stunt_type"] == "wire_work")
    assert (rule["min_crew_signoffs"], rule["max_wind_speed_kmh"]) == (5, 30)
    assert admin.delete("/safety-rules/wire_work").status_code == 409  # in use


def test_no_approval_without_a_record(admin, make_scene, monkeypatch):
    """If the check cannot be saved the caller must get an error, never "approved"."""
    from mcp_server import main as service
    from fastapi import HTTPException

    scene = make_scene(**SAFE_FALL)

    async def broken(*_, **__):
        raise HTTPException(503, "disk full")

    monkeypatch.setattr(service, "_save", broken)
    reply = admin.post(f"/check/{scene['id']}")
    assert reply.status_code >= 500 and "approved" not in reply.text


def test_scene_number_needs_the_right_production(admin, make_scene, production):
    scene = make_scene()
    other = admin.post("/productions", json={"name": "Other"}).json()
    number = scene["scene_number"]
    assert admin.post(f"/check/{number}", params={"production_id": production["id"]}).status_code == 200
    assert admin.post(f"/check/{number}", params={"production_id": other["id"]}).status_code == 404
    assert admin.post(f"/check/{number}").status_code == 404
    assert admin.post(f"/check/{number[:-2]}", params={"production_id": production["id"]}).status_code == 404


def test_override_names_the_signed_in_person(people, make_scene):
    scene = make_scene()
    check = people["ad"].post(f"/check/{scene['id']}").json()
    url = f"/compliance-checks/{check['check_id']}/override"
    lead = people["safety_lead"]
    assert lead.post(url, json={"reason": "ok"}).status_code == 422
    # The old API trusted a user id sent by the caller.
    assert lead.post(url, json={"reason": "Walked the set twice", "user_id": "someone"}).status_code == 422
    done = lead.post(url, json={"reason": "Walked the set twice"})
    assert done.status_code == 201 and done.json()["overridden_by_user_id"] == lead.user["id"]
    assert lead.get(f"/scenes/{scene['id']}").json()["latest_compliance_status"] == "approved"
    history = lead.get("/compliance-history", params={"scene_id": scene["id"]}).json()
    assert [h["status"] for h in history] == ["approved", "blocked"]  # the blocked check is still there
    assert history[0]["overridden_by_name"] == "Safety_Lead"
    assert lead.post(url, json={"reason": "Trying a second time"}).status_code == 409


def test_stale_check_cannot_be_overridden(admin, make_scene):
    scene = make_scene()
    check = admin.post(f"/check/{scene['id']}").json()
    admin.put(f"/scenes/{scene['id']}", json={"forecast_wind_kmh": 90})
    reply = admin.post(f"/compliance-checks/{check['check_id']}/override", json={"reason": "Looks fine to me"})
    assert reply.status_code == 409


def test_run_all_counts_every_scene(admin, production, make_scene):
    for _ in range(3):
        make_scene(**SAFE_FALL)
    make_scene()
    archived = make_scene()
    admin.delete(f"/scenes/{archived['id']}")
    result = admin.post("/run-all-checks", params={"production_id": production["id"]}).json()
    assert {k: result[k] for k in ("total", "approved", "blocked", "error")} == {
        "total": 4, "approved": 3, "blocked": 1, "error": 0}


def test_archiving_keeps_the_history(admin, make_scene):
    scene = make_scene()
    admin.post(f"/check/{scene['id']}")
    assert admin.delete(f"/scenes/{scene['id']}").status_code == 200
    assert admin.get(f"/scenes/{scene['id']}").status_code == 404
    assert len(admin.get("/compliance-history", params={"scene_id": scene["id"]}).json()) == 1


def test_grafana_failure_does_not_change_the_verdict(admin, make_scene, monkeypatch):
    monkeypatch.setenv("GRAFANA_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("GRAFANA_API_KEY", "x")
    before = grafana_client.get_grafana_telemetry_stats()["failed_pushes"]
    result = admin.post(f"/check/{make_scene(**SAFE_FALL)['id']}").json()
    assert result["status"] == "approved" and result["grafana"] == {"pushed": False, "reason": "delivery_failed"}
    assert grafana_client.get_grafana_telemetry_stats()["failed_pushes"] == before + 1


@pytest.mark.parametrize("field, value", [
    ("forecast_wind_kmh", -1), ("forecast_wind_kmh", "NaN"), ("crew_signoffs", -2), ("shoot_date", "tomorrow"),
    ("unknown_field", 1),
])
def test_bad_scene_values_are_refused(admin, make_scene, field, value):
    assert admin.put(f"/scenes/{make_scene()['id']}", json={field: value}).status_code == 422


def test_data_service_is_not_reachable_from_outside():
    from api.main import app
    assert all(getattr(route, "app", None) is not data_service for route in app.routes)
