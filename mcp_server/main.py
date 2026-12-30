"""
CineOps Guard data service: the only code that reads or writes production data.

It runs inside the API process and is called through agent/mcp_client.py. It trusts its caller, so it
must never be exposed on a network port: sign-in and permissions are enforced in api/.
"""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import String, case, cast, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from .database import (
    ActorProfile, AuthSession, AuthToken, ComplianceCheck, Dailies, MediaAsset, Production, RehearsalSession,
    SafetyRule, Scene, Script, User, get_db, utcnow,
)
from .models import (
    ActorProfileCreate, ActorProfileOut, ApproveAssetRequest, AssetType, ComplianceCheckCreate, ComplianceCheckOut,
    ComplianceHistoryItem, DailiesCreate, DailiesOut, DailiesUpdate, MediaAssetCreate, MediaAssetOut,
    OverrideRequest, ProductionCreate, ProductionOut, ProductionUpdate, RehearsalSessionCreate, RehearsalSessionEnd,
    RehearsalSessionOut, SafetyRuleCreate, SafetyRuleOut, SafetyRuleUpdate, SceneCreate, SceneOut, SceneStatus,
    SceneUpdate, ScriptCreate, ScriptOut, ScriptUpdate, UserCreate, UserOut, UserUpdate,
)

app = FastAPI(title="CineOps Guard data service", version="3.0.0")

# The scene facts the safety check reads. Changing one makes earlier checks outdated.
SAFETY_FIELDS = {"stunt_type", "forecast_wind_kmh", "stunt_coordinator_assigned", "medic_onset", "crew_signoffs",
                 "equipment_confirmed"}


async def _get(db: AsyncSession, model, id: str, label: str):
    row = await db.get(model, id)
    if row is None or getattr(row, "archived_at", None):
        raise HTTPException(404, f"{label} not found")
    return row


async def _save(db: AsyncSession, row, conflict: str = "This conflicts with existing data"):
    db.add(row)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, conflict) from None
    await db.refresh(row)
    return row


# ─── Productions ─────────────────────────────────────────────────────
@app.get("/productions", response_model=List[ProductionOut])
async def list_productions(db: AsyncSession = Depends(get_db)):
    query = select(Production).where(Production.archived_at.is_(None)).order_by(desc(Production.created_at))
    return (await db.execute(query)).scalars().all()


@app.get("/productions/{id}", response_model=ProductionOut)
async def get_production(id: str, db: AsyncSession = Depends(get_db)):
    return await _get(db, Production, id, "Production")


@app.post("/productions", response_model=ProductionOut, status_code=201)
async def create_production(body: ProductionCreate, db: AsyncSession = Depends(get_db)):
    return await _save(db, Production(**body.model_dump()), "The owner does not exist")


@app.put("/productions/{id}", response_model=ProductionOut)
async def update_production(id: str, body: ProductionUpdate, db: AsyncSession = Depends(get_db)):
    production = await _get(db, Production, id, "Production")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(production, key, value)
    return await _save(db, production, "The owner does not exist")


@app.delete("/productions/{id}")
async def delete_production(id: str, db: AsyncSession = Depends(get_db)):
    """Archive: hidden everywhere, but scenes and their safety history stay in the database."""
    production = await _get(db, Production, id, "Production")
    production.archived_at = utcnow()
    await db.commit()
    return {"status": "archived", "id": id}


# ─── Scenes ──────────────────────────────────────────────────────────
def _scenes_with_latest_check():
    """One query for scenes and their latest check. Returns (query, status expression)."""
    ranked = select(
        ComplianceCheck.id, ComplianceCheck.scene_id,
        func.row_number().over(
            partition_by=ComplianceCheck.scene_id, order_by=desc(ComplianceCheck.created_at)
        ).label("position"),
    ).subquery()
    current = ComplianceCheck.created_at >= func.coalesce(Scene.safety_changed_at, ComplianceCheck.created_at)
    current &= ComplianceCheck.created_at >= func.coalesce(SafetyRule.updated_at, ComplianceCheck.created_at)
    status = case((current, cast(ComplianceCheck.status, String)), else_="unchecked").label("status")
    query = (
        select(Scene, ComplianceCheck, status)
        .join(Production, Production.id == Scene.production_id)
        .outerjoin(ranked, (ranked.c.scene_id == Scene.id) & (ranked.c.position == 1))
        .outerjoin(ComplianceCheck, ComplianceCheck.id == ranked.c.id)
        .outerjoin(SafetyRule, SafetyRule.stunt_type == Scene.stunt_type)
        .where(Scene.archived_at.is_(None), Production.archived_at.is_(None))
    )
    return query, status


def _scene_out(scene: Scene, check: Optional[ComplianceCheck], status: str) -> SceneOut:
    out = SceneOut.model_validate(scene)
    if check:
        out.last_checked_at = ComplianceCheckOut.model_validate(check).created_at
        out.check_outdated = status == "unchecked"
        if not out.check_outdated:
            out.latest_compliance_status = check.status
            out.latest_check_id = check.id
            out.latest_violations = check.violations or []
    return out


@app.get("/scenes", response_model=List[SceneOut])
async def list_scenes(
    production_id: Optional[str] = None,
    status: Optional[SceneStatus] = None,
    shoot_date: Optional[date] = None,
    stunt_type: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query, status_column = _scenes_with_latest_check()
    if production_id:
        query = query.where(Scene.production_id == production_id)
    if status:
        query = query.where(status_column == status)
    if shoot_date:
        query = query.where(Scene.shoot_date == shoot_date)
    if stunt_type:
        query = query.where(Scene.stunt_type == stunt_type)
    query = query.order_by(Scene.scene_number, Scene.id).offset(offset).limit(limit)
    return [_scene_out(*row) for row in (await db.execute(query)).all()]


@app.get("/scenes/{scene_id}", response_model=SceneOut)
async def get_scene(scene_id: str, production_id: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    """By id, or by scene number when a production is given. Never a guess: a check must not hit another scene."""
    query, _ = _scenes_with_latest_check()
    rows = (await db.execute(query.where(Scene.id == scene_id))).all()
    if not rows and production_id:
        rows = (await db.execute(query.where(
            Scene.production_id == production_id, func.lower(Scene.scene_number) == scene_id.lower()
        ))).all()
    if not rows:
        raise HTTPException(404, "Scene not found")
    if len(rows) > 1:
        raise HTTPException(409, f"{len(rows)} scenes are numbered '{scene_id}' in this production. Use the scene id.")
    return _scene_out(*rows[0])



@app.post("/scenes", response_model=SceneOut, status_code=201)
async def create_scene(body: SceneCreate, db: AsyncSession = Depends(get_db)):
    await _get(db, Production, body.production_id, "Production")
    scene = await _save(db, Scene(**body.model_dump(exclude_none=True)), "The script does not exist")
    return SceneOut.model_validate(scene)


@app.put("/scenes/{scene_id}", response_model=SceneOut)
async def update_scene(scene_id: str, body: SceneUpdate, db: AsyncSession = Depends(get_db)):
    """Only the fields sent are changed. Sending null clears shoot_date and forecast_wind_kmh."""
    scene = await _get(db, Scene, scene_id, "Scene")
    clearable = {"shoot_date", "forecast_wind_kmh", "risk_rating"}
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is None and key not in clearable:
            continue
        if key in SAFETY_FIELDS and getattr(scene, key) != value:
            scene.safety_changed_at = utcnow()
        setattr(scene, key, value)
    await db.commit()
    return await get_scene(scene_id, None, db)


@app.delete("/scenes/{scene_id}")
async def delete_scene(scene_id: str, db: AsyncSession = Depends(get_db)):
    """Archive: the scene disappears from the schedule, its safety history does not."""
    scene = await _get(db, Scene, scene_id, "Scene")
    scene.archived_at = utcnow()
    await db.commit()
    return {"status": "archived", "id": scene_id}


# ─── Safety rules ────────────────────────────────────────────────────
@app.get("/safety-rules", response_model=List[SafetyRuleOut])
async def list_safety_rules(db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(SafetyRule).order_by(SafetyRule.stunt_type))).scalars().all()


@app.get("/safety-rules/{stunt_type}", response_model=SafetyRuleOut)
async def get_safety_rule(stunt_type: str, db: AsyncSession = Depends(get_db)):
    """Exact match only. Guessing the nearest rule could apply a weaker one."""
    return await _get(db, SafetyRule, stunt_type, "Safety rule")


@app.post("/safety-rules", response_model=SafetyRuleOut, status_code=201)
async def create_safety_rule(body: SafetyRuleCreate, db: AsyncSession = Depends(get_db)):
    rule = SafetyRule(**body.model_dump(), updated_at=utcnow())
    return await _save(db, rule, f"A rule for '{body.stunt_type}' already exists")


@app.put("/safety-rules/{stunt_type}", response_model=SafetyRuleOut)
async def update_safety_rule(stunt_type: str, body: SafetyRuleUpdate, db: AsyncSession = Depends(get_db)):
    rule = await _get(db, SafetyRule, stunt_type, "Safety rule")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(rule, key, value)
    rule.updated_at = utcnow()  # approvals made under the old rule stop counting
    return await _save(db, rule)


@app.delete("/safety-rules/{stunt_type}")
async def delete_safety_rule(stunt_type: str, db: AsyncSession = Depends(get_db)):
    rule = await _get(db, SafetyRule, stunt_type, "Safety rule")
    used_by = (await db.execute(
        select(func.count()).select_from(Scene).where(Scene.stunt_type == stunt_type, Scene.archived_at.is_(None))
    )).scalar_one()
    if used_by:
        raise HTTPException(409, f"{used_by} scene(s) use this rule. Change their stunt type first.")
    await db.delete(rule)
    await db.commit()
    return {"status": "deleted", "stunt_type": stunt_type}


# ─── Compliance checks (append-only) ─────────────────────────────────
@app.get("/compliance-history", response_model=List[ComplianceHistoryItem])
async def get_compliance_history(
    scene_id: Optional[str] = None,
    production_id: Optional[str] = None,
    stunt_type: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    overrider, requester = aliased(User), aliased(User)
    query = (
        select(ComplianceCheck, Scene.scene_number, Scene.production_id, overrider.display_name,
               requester.display_name)
        .join(Scene, Scene.id == ComplianceCheck.scene_id)
        .outerjoin(overrider, overrider.id == ComplianceCheck.overridden_by_user_id)
        .outerjoin(requester, requester.id == ComplianceCheck.requested_by_user_id)
    )
    if scene_id:
        query = query.where(ComplianceCheck.scene_id == scene_id)
    if production_id:
        query = query.where(Scene.production_id == production_id)
    if stunt_type:
        query = query.where(Scene.stunt_type == stunt_type)
    rows = (await db.execute(query.order_by(desc(ComplianceCheck.created_at)).limit(limit))).all()
    return [
        ComplianceHistoryItem(
            **ComplianceCheckOut.model_validate(check).model_dump(), scene_number=number, production_id=production,
            overridden_by_name=overridden_by, requested_by_name=requested_by,
        )
        for check, number, production, overridden_by, requested_by in rows
    ]


@app.post("/compliance-checks", response_model=ComplianceCheckOut, status_code=201)
async def write_compliance_check(body: ComplianceCheckCreate, db: AsyncSession = Depends(get_db)):
    await _get(db, Scene, body.scene_id, "Scene")
    return await _save(db, ComplianceCheck(**body.model_dump()))


@app.post("/compliance-checks/{check_id}/grafana-delivered", response_model=ComplianceCheckOut)
async def mark_grafana_delivered(check_id: str, db: AsyncSession = Depends(get_db)):
    check = await _get(db, ComplianceCheck, check_id, "Compliance check")
    check.grafana_pushed = True
    return await _save(db, check)


@app.post("/compliance-checks/{check_id}/override", response_model=ComplianceCheckOut, status_code=201)
async def override_compliance(check_id: str, body: OverrideRequest, db: AsyncSession = Depends(get_db)):
    """Adds a new approved row with the person and reason. The blocked row stays as it was."""
    original = await _get(db, ComplianceCheck, check_id, "Compliance check")
    if original.status != "blocked":
        raise HTTPException(409, "Only a blocked check can be overridden")
    scene = await get_scene(original.scene_id, None, db)
    if scene.latest_check_id != check_id:
        raise HTTPException(409, "This is no longer the scene's current check. Run the check again first.")
    return await _save(db, ComplianceCheck(
        scene_id=original.scene_id, status="approved", violations=[], checked_by_agent="human_override",
        requested_by_user_id=body.user_id, overridden_by_user_id=body.user_id, override_reason=body.reason,
    ), "The user does not exist")


# ─── Scripts ─────────────────────────────────────────────────────────
@app.get("/scripts/{script_id}", response_model=ScriptOut)
async def get_script(script_id: str, db: AsyncSession = Depends(get_db)):
    return await _get(db, Script, script_id, "Script")


@app.post("/scripts", response_model=ScriptOut, status_code=201)
async def create_script(body: ScriptCreate, db: AsyncSession = Depends(get_db)):
    await _get(db, Production, body.production_id, "Production")
    return await _save(db, Script(**body.model_dump()))


@app.patch("/scripts/{script_id}", response_model=ScriptOut)
async def update_script(script_id: str, body: ScriptUpdate, db: AsyncSession = Depends(get_db)):
    script = await _get(db, Script, script_id, "Script")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(script, key, value)
    return await _save(db, script)


# ─── Actor profiles ──────────────────────────────────────────────────
@app.get("/actor-profiles", response_model=List[ActorProfileOut])
async def list_actor_profiles(production_id: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    query = select(ActorProfile).order_by(ActorProfile.character_name)
    if production_id:
        query = query.where(ActorProfile.production_id == production_id)
    return (await db.execute(query)).scalars().all()


@app.post("/actor-profiles", response_model=ActorProfileOut, status_code=201)
async def create_or_update_actor_profile(body: ActorProfileCreate, db: AsyncSession = Depends(get_db)):
    """Merges scenes and dialogue into the character's profile when it already exists."""
    await _get(db, Production, body.production_id, "Production")
    profile = (await db.execute(select(ActorProfile).where(
        ActorProfile.production_id == body.production_id,
        func.lower(ActorProfile.character_name) == body.character_name.lower(),
    ))).scalars().first()
    if not profile:
        return await _save(db, ActorProfile(**body.model_dump(exclude_none=True)))
    profile.assigned_scene_ids = sorted({*(profile.assigned_scene_ids or []), *body.assigned_scene_ids})
    profile.dialogues_by_scene = {**(profile.dialogues_by_scene or {}), **body.dialogues_by_scene}
    if body.actor_name is not None:
        profile.actor_name = body.actor_name
    if body.bio_notes is not None:
        profile.bio_notes = body.bio_notes
    return await _save(db, profile)


# ─── Media assets ────────────────────────────────────────────────────
@app.get("/media-assets", response_model=List[MediaAssetOut])
async def list_media_assets(
    scene_id: Optional[str] = None, type: Optional[AssetType] = None, db: AsyncSession = Depends(get_db)
):
    query = select(MediaAsset).order_by(desc(MediaAsset.created_at))
    if scene_id:
        query = query.where(MediaAsset.scene_id == scene_id)
    if type:
        query = query.where(MediaAsset.type == type)
    return (await db.execute(query)).scalars().all()


@app.post("/media-assets", response_model=MediaAssetOut, status_code=201)
async def write_media_asset(body: MediaAssetCreate, db: AsyncSession = Depends(get_db)):
    await _get(db, Scene, body.scene_id, "Scene")
    return await _save(db, MediaAsset(**body.model_dump()))


@app.post("/media-assets/{asset_id}/approve", response_model=MediaAssetOut)
async def approve_media_asset(asset_id: str, body: ApproveAssetRequest, db: AsyncSession = Depends(get_db)):
    asset = await _get(db, MediaAsset, asset_id, "Asset")
    asset.approved, asset.approved_by_user_id = True, body.user_id
    return await _save(db, asset, "The user does not exist")


# ─── Rehearsal sessions ──────────────────────────────────────────────
@app.get("/rehearsal-sessions", response_model=List[RehearsalSessionOut])
async def list_rehearsal_sessions(
    actor_id: Optional[str] = None, scene_id: Optional[str] = None, db: AsyncSession = Depends(get_db)
):
    query = select(RehearsalSession).order_by(desc(RehearsalSession.started_at)).limit(200)
    if actor_id:
        query = query.where(RehearsalSession.actor_id == actor_id)
    if scene_id:
        query = query.where(RehearsalSession.scene_id == scene_id)
    return (await db.execute(query)).scalars().all()


@app.get("/rehearsal-sessions/{session_id}", response_model=RehearsalSessionOut)
async def get_rehearsal_session(session_id: str, db: AsyncSession = Depends(get_db)):
    return await _get(db, RehearsalSession, session_id, "Session")


@app.post("/rehearsal-sessions", response_model=RehearsalSessionOut, status_code=201)
async def create_rehearsal_session(body: RehearsalSessionCreate, db: AsyncSession = Depends(get_db)):
    await _get(db, Scene, body.scene_id, "Scene")
    return await _save(db, RehearsalSession(**body.model_dump()), "The user does not exist")


@app.patch("/rehearsal-sessions/{session_id}", response_model=RehearsalSessionOut)
async def end_rehearsal_session(session_id: str, body: RehearsalSessionEnd, db: AsyncSession = Depends(get_db)):
    session = await _get(db, RehearsalSession, session_id, "Session")
    session.ended_at = utcnow()
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(session, key, value)
    return await _save(db, session)


# ─── Dailies ─────────────────────────────────────────────────────────
@app.get("/dailies", response_model=List[DailiesOut])
async def list_dailies(
    scene_id: Optional[str] = None, production_id: Optional[str] = None, db: AsyncSession = Depends(get_db)
):
    query = select(Dailies).order_by(desc(Dailies.created_at)).limit(200)
    if scene_id:
        query = query.where(Dailies.scene_id == scene_id)
    if production_id:
        query = query.join(Scene, Scene.id == Dailies.scene_id).where(Scene.production_id == production_id)
    return (await db.execute(query)).scalars().all()


@app.get("/dailies/{dailies_id}", response_model=DailiesOut)
async def get_dailies(dailies_id: str, db: AsyncSession = Depends(get_db)):
    return await _get(db, Dailies, dailies_id, "Clip")


@app.post("/dailies", response_model=DailiesOut, status_code=201)
async def create_dailies(body: DailiesCreate, db: AsyncSession = Depends(get_db)):
    await _get(db, Scene, body.scene_id, "Scene")
    return await _save(db, Dailies(**body.model_dump()))


@app.patch("/dailies/{dailies_id}", response_model=DailiesOut)
async def update_dailies(dailies_id: str, body: DailiesUpdate, db: AsyncSession = Depends(get_db)):
    clip = await _get(db, Dailies, dailies_id, "Clip")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(clip, key, value)
    return await _save(db, clip)


# ─── Users ───────────────────────────────────────────────────────────
@app.get("/users", response_model=List[UserOut])
async def list_users(db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(User).order_by(User.display_name))).scalars().all()


@app.post("/users", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, db: AsyncSession = Depends(get_db)):
    return await _save(db, User(**body.model_dump()), "Someone already uses this email address")


async def _require_another_admin(db: AsyncSession, user: User) -> None:
    others = (await db.execute(select(func.count()).select_from(User).where(
        User.role == "admin", User.disabled_at.is_(None), User.id != user.id
    ))).scalar_one()
    if not others:
        raise HTTPException(409, "This is the only active admin. Make someone else an admin first.")


async def _revoke_access(db: AsyncSession, user_id: str) -> None:
    await db.execute(AuthSession.__table__.delete().where(AuthSession.user_id == user_id))
    await db.execute(AuthToken.__table__.delete().where(AuthToken.user_id == user_id))


@app.put("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserUpdate, db: AsyncSession = Depends(get_db)):
    user = await _get(db, User, user_id, "User")
    changes = body.model_dump(exclude_none=True)
    disabled = changes.pop("disabled", None)
    active_admin = user.role == "admin" and not user.disabled_at
    if active_admin and (disabled or changes.get("role", "admin") != "admin"):
        await _require_another_admin(db, user)
    if "email" in changes and changes["email"] != user.email:
        user.email_verified_at = user.google_sub = None
    for key, value in changes.items():
        setattr(user, key, value)
    if disabled is not None:
        user.disabled_at = utcnow() if disabled else None
        await _revoke_access(db, user_id)
    return await _save(db, user, "Someone already uses this email address")


@app.delete("/users/{user_id}")
async def delete_user(user_id: str, db: AsyncSession = Depends(get_db)):
    """Deactivate. The person's name must stay attached to the overrides and approvals they made."""
    await update_user(user_id, UserUpdate(disabled=True), db)
    return {"status": "deactivated", "id": user_id}
