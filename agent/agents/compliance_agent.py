"""
The safety gate. A scene's status is decided here by comparing recorded facts with the written rule
for its stunt type. No model takes part in the decision.

Anything unknown counts against approval: a missing rule, a missing wind forecast, an unconfirmed person.
"""

from __future__ import annotations

import asyncio
import logging

from agent import grafana_client
from agent.mcp_client import DataError, mcp

logger = logging.getLogger("cineops.compliance")


def _plain(name: str) -> str:
    return name.replace("_", " ")


def find_violations(scene: dict, rule: dict | None) -> list[str]:
    stunt_type = scene.get("stunt_type") or "unclassified"
    if rule is None:
        return [f"No safety rule exists for stunt type '{_plain(stunt_type)}'. Choose a type that has a rule, "
                "or ask an admin to add one."]

    violations = []
    if rule["requires_stunt_coordinator"] and not scene.get("stunt_coordinator_assigned"):
        violations.append("No stunt coordinator assigned.")
    if rule["requires_medic_onset"] and not scene.get("medic_onset"):
        violations.append("No on-set medic confirmed.")

    wind, limit = scene.get("forecast_wind_kmh"), rule["max_wind_speed_kmh"]
    if wind is None:
        if stunt_type != "none":
            violations.append("No wind forecast recorded. Enter 0 for an interior.")
    elif wind > limit:
        violations.append(f"Forecast wind {wind:g} km/h exceeds the {limit:g} km/h limit for {_plain(stunt_type)}.")

    signoffs, needed = scene.get("crew_signoffs") or 0, rule["min_crew_signoffs"]
    if signoffs < needed:
        violations.append(f"Only {signoffs} of {needed} required crew sign-offs.")

    missing = sorted(set(rule["required_equipment"] or []) - set(scene.get("equipment_confirmed") or []))
    if missing:
        violations.append(f"Missing required equipment: {', '.join(map(_plain, missing))}.")
    return violations


async def check_scene(scene_id: str, *, production_id: str | None = None, user_id: str | None = None,
                      checked_by: str = "compliance_check") -> dict:
    """Check one scene and record the result. Raises DataError if the scene is unknown or recording fails:
    an approval that is not in the audit trail must never be reported."""
    scene = await mcp.get(f"/scenes/{scene_id}", production_id=production_id)
    rule = next((r for r in await mcp.get("/safety-rules") if r["stunt_type"] == scene["stunt_type"]), None)
    violations = find_violations(scene, rule)
    status = "blocked" if violations else "approved"

    check = await mcp.post("/compliance-checks", {
        "scene_id": scene["id"], "status": status, "violations": violations, "checked_by_agent": checked_by,
        "requested_by_user_id": user_id,
    })
    grafana = await asyncio.to_thread(
        grafana_client.push_compliance_event, scene["scene_number"], status,
        reason="; ".join(violations) or None, stunt_type=scene["stunt_type"],
    )
    if grafana["pushed"]:
        try:
            await mcp.post(f"/compliance-checks/{check['id']}/grafana-delivered")
        except DataError:
            logger.exception("could not record Grafana delivery", extra={"check_id": check["id"]})

    return {
        "status": status, "scene_id": scene["id"], "scene_number": scene["scene_number"],
        "stunt_type": scene["stunt_type"], "violations": violations, "check_id": check["id"],
        "checked_at": check["created_at"], "grafana": grafana,
    }


async def check_production(production_id: str, *, user_id: str | None = None) -> dict:
    """Check every scene in a production. A scene that could not be checked is reported, never skipped."""
    scenes, page = [], 500
    while batch := await mcp.get("/scenes", production_id=production_id, limit=page, offset=len(scenes)):
        scenes += batch
    gate = asyncio.Semaphore(5)

    async def one(scene: dict) -> dict:
        async with gate:
            try:
                return await check_scene(scene["id"], user_id=user_id)
            except Exception:
                logger.exception("check failed", extra={"scene_id": scene["id"]})
                return {"status": "error", "scene_id": scene["id"], "scene_number": scene["scene_number"],
                        "violations": [], "error": "This scene could not be checked."}

    results = await asyncio.gather(*(one(scene) for scene in scenes))
    counts = {status: sum(r["status"] == status for r in results) for status in ("approved", "blocked", "error")}
    return {"production_id": production_id, "total": len(results), **counts, "results": results}
