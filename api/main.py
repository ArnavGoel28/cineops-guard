"""
CineOps Guard API.

Every route needs a signed-in user except the health checks and the sign-in routes. Role rules live in
mcp_server/permissions.py. Production data is read and written through agent/mcp_client.py.

Run:  uvicorn api.main:app --reload --port 8080
Docs: http://localhost:8080/docs
"""

from __future__ import annotations

import asyncio
import json
import logging
import mimetypes
import os
import re
import secrets
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, List, Optional

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from pydantic import Field, StringConstraints  # noqa: E402
from sqlalchemy import text  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402

from api import auth, chat, logs  # noqa: E402

logs.configure()

from agent import ai, storage  # noqa: E402
from agent.agents import (  # noqa: E402
    audio_agent, compliance_agent, dailies_agent, rehearsal_agent, script_intake_agent, storyboard_agent,
)
from agent.grafana_client import get_grafana_telemetry_stats  # noqa: E402
from agent.mcp_client import DataError, mcp  # noqa: E402
from agent.ml.boxoffice_model import boxoffice_predictor  # noqa: E402
from agent.ml.feature_extractor import MoviePredictionInput  # noqa: E402
from agent.secret_manager import init_secrets  # noqa: E402
from api.auth import CurrentUser, ai_requests, audit, require  # noqa: E402
from api.jobs import JobOut, get_job, list_jobs, start_job, stop_jobs  # noqa: E402
from mcp_server.database import User, engine, init_db  # noqa: E402
from mcp_server.models import (  # noqa: E402
    AssetType, BoxOfficePredictionRequest, In, Name, ProductionUpdate, Reason, SafetyRuleCreate,
    SafetyRuleUpdate, SceneBatch, SceneCreate, SceneStatus, SceneUpdate, UserCreate, UserUpdate,
)
from mcp_server.permissions import can  # noqa: E402

logger = logging.getLogger("cineops.api")

MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = int(os.getenv("MAX_VIDEO_MB", "500")) * 1024 * 1024
VIDEO_TYPES = {"video/mp4": "mp4", "video/quicktime": "mov", "video/webm": "webm"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # A failure here must stop the server: running without a database would lose safety records.
    await asyncio.to_thread(init_secrets)
    await init_db()
    await auth.bootstrap_admin()
    if os.getenv("SEED_DEMO", "").lower() == "true":
        from db.seed import seed_demo

        await seed_demo()
    yield
    await stop_jobs()
    await engine.dispose()


app = FastAPI(title="CineOps Guard API", version="3.0.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(chat.router)

# Holds only the short-lived OAuth state while someone is at Google's sign-in page.
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SESSION_SECRET") or secrets.token_hex(32),
                   session_cookie="cineops_oauth", max_age=600, same_site="lax", https_only=auth.SECURE_COOKIES)


def _origin_allowed(origin: Optional[str]) -> bool:
    return origin is None or origin == auth.APP_URL


@app.middleware("http")
async def guard(request: Request, call_next):
    """Request id and log line, upload ceiling, cross-site request protection, response headers."""
    id = request.headers.get("x-request-id", "")
    id = id if re.fullmatch(r"[\w-]{8,64}", id) else uuid.uuid4().hex
    token = logs.request_id.set(id)
    started = time.perf_counter()
    try:
        length = request.headers.get("content-length", "0")
        if request.method not in ("GET", "HEAD", "OPTIONS") and (
            # Another site cannot add this header without a CORS preflight, which only APP_URL passes.
            "x-requested-with" not in request.headers or not _origin_allowed(request.headers.get("origin"))
        ):
            response: Response = JSONResponse({"detail": "Cross-site request refused"}, 403)
        elif "transfer-encoding" in request.headers:  # the form parser would spool it to disk unbounded
            response = JSONResponse({"detail": "Send a Content-Length"}, 411)
        elif not length.isdigit() or int(length) > MAX_VIDEO_BYTES + 1_000_000:
            response = JSONResponse({"detail": "This file is too large"}, 413)
        else:
            response = await call_next(request)
        response.headers["X-Request-Id"] = id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers.setdefault("Cache-Control", "no-store")
        if auth.SECURE_COOKIES:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if not request.url.path.startswith("/health"):
            logger.info("request", extra={"method": request.method, "path": request.url.path,
                                          "status": response.status_code,
                                          "ms": round((time.perf_counter() - started) * 1000, 1)})
        return response
    finally:
        logs.request_id.reset(token)


app.add_middleware(CORSMiddleware, allow_origins=[auth.APP_URL], allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Content-Type", "X-Requested-With"])


@app.exception_handler(DataError)
async def data_error(_: Request, error: DataError):
    return JSONResponse({"detail": error.detail}, error.status)


@app.exception_handler(ai.AIError)
async def ai_error(_: Request, error: ai.AIError):
    return JSONResponse({"detail": str(error)}, 503)


@app.exception_handler(Exception)
async def unexpected_error(_: Request, error: Exception):
    logger.error("unhandled error", exc_info=error)
    return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, 500)


def body_of(model) -> dict:
    return model.model_dump(mode="json", exclude_unset=True)


def limit_ai(user: User) -> None:
    ai_requests.check(user.id)
    ai_requests.hit(user.id)


# ─── Health ──────────────────────────────────────────────────────────
@app.get("/health/live", tags=["health"])
async def live():
    """The process is running."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
async def ready():
    """The process can serve requests: the database answers."""
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        logger.exception("database is not reachable")
        return JSONResponse({"status": "unavailable", "database": "unreachable"}, 503)
    return {"status": "ok", "database": "ok"}


app.get("/health", tags=["health"])(ready)


@app.get("/api/test-gemini", tags=["system"])
async def test_gemini(user: Annotated[User, require("system:view")]):
    """Send one tiny request to Gemini, to find out whether the configured key works."""
    limit_ai(user)
    if not ai.is_configured():
        return {"status": "error", "message": "No Gemini API key is set up.", "model": ai.TEXT_MODEL}
    try:
        await ai.generate("connection_test", ai.TEXT_MODEL, "Reply with the word ok.")
    except ai.AIError as error:
        return {"status": "error", "message": str(error), "model": ai.TEXT_MODEL}
    return {"status": "success", "message": "Gemini answered.", "model": ai.TEXT_MODEL}


@app.get("/grafana/stats", tags=["system"])
async def grafana_stats(_: CurrentUser):
    return get_grafana_telemetry_stats()


# ─── Safety checks ───────────────────────────────────────────────────
@app.post("/check/{scene_id}", tags=["safety"])
async def check_scene(scene_id: str, user: Annotated[User, require("check:run")],
                      production_id: Optional[str] = None):
    """Check one scene, by id, or by scene number together with production_id."""
    return await compliance_agent.check_scene(scene_id, production_id=production_id, user_id=user.id)


@app.post("/run-all-checks", tags=["safety"])
async def run_all_checks(production_id: str, user: Annotated[User, require("check:run")]):
    await mcp.get(f"/productions/{production_id}")
    return await compliance_agent.check_production(production_id, user_id=user.id)


@app.get("/compliance-history", tags=["safety"])
async def compliance_history(_: CurrentUser, scene_id: Optional[str] = None, production_id: Optional[str] = None,
                             stunt_type: Optional[str] = None, limit: int = 50):
    return await mcp.get("/compliance-history", scene_id=scene_id, production_id=production_id,
                         stunt_type=stunt_type, limit=limit)


class Override(In):
    reason: Reason


@app.post("/compliance-checks/{check_id}/override", status_code=201, tags=["safety"])
async def override_check(check_id: str, body: Override, user: Annotated[User, require("check:override")]):
    """Approve a blocked scene on the signed-in person's own authority, with a written reason."""
    result = await mcp.post(f"/compliance-checks/{check_id}/override", {"user_id": user.id, "reason": body.reason})
    await audit(user.id, "check_overridden", check_id, scene_id=result["scene_id"])
    return result


@app.get("/safety-rules", tags=["safety"])
async def list_safety_rules(_: CurrentUser):
    return await mcp.get("/safety-rules")


@app.post("/safety-rules", status_code=201, tags=["safety"])
async def create_safety_rule(body: SafetyRuleCreate, user: Annotated[User, require("rule:write")]):
    rule = await mcp.post("/safety-rules", body_of(body))
    await audit(user.id, "rule_created", rule["stunt_type"], **rule)
    return rule


@app.put("/safety-rules/{stunt_type}", tags=["safety"])
async def update_safety_rule(stunt_type: str, body: SafetyRuleUpdate, user: Annotated[User, require("rule:write")]):
    before = await mcp.get(f"/safety-rules/{stunt_type}")
    rule = await mcp.put(f"/safety-rules/{stunt_type}", body_of(body))
    await audit(user.id, "rule_changed", stunt_type, before=before, after=rule)
    return rule


@app.delete("/safety-rules/{stunt_type}", tags=["safety"])
async def delete_safety_rule(stunt_type: str, user: Annotated[User, require("rule:write")]):
    before = await mcp.get(f"/safety-rules/{stunt_type}")
    result = await mcp.delete(f"/safety-rules/{stunt_type}")
    await audit(user.id, "rule_deleted", stunt_type, before=before)
    return result


# ─── Productions ─────────────────────────────────────────────────────
@app.get("/productions", tags=["productions"])
async def list_productions(_: CurrentUser):
    return await mcp.get("/productions")


class NewProduction(In):
    name: Name


@app.post("/productions", status_code=201, tags=["productions"])
async def create_production(body: NewProduction, user: Annotated[User, require("production:create")]):
    return await mcp.post("/productions", {"name": body.name, "owner_id": user.id})


async def _managed_production(id: str, user: User) -> dict:
    production = await mcp.get(f"/productions/{id}")
    if not (can(user.role, "production:manage") or production["owner_id"] == user.id):
        raise HTTPException(403, "Only an admin or the production's owner can do this")
    return production


@app.put("/productions/{id}", tags=["productions"])
async def update_production(id: str, body: ProductionUpdate, user: CurrentUser):
    await _managed_production(id, user)
    return await mcp.put(f"/productions/{id}", body_of(body))


@app.delete("/productions/{id}", tags=["productions"])
async def delete_production(id: str, user: CurrentUser):
    """Archives the production. Its scenes and safety history are kept."""
    production = await _managed_production(id, user)
    result = await mcp.delete(f"/productions/{id}")
    await audit(user.id, "production_archived", id, name=production["name"])
    return result


# ─── Scenes ──────────────────────────────────────────────────────────
@app.get("/scenes", tags=["scenes"])
async def list_scenes(_: CurrentUser, production_id: Optional[str] = None, status: Optional[SceneStatus] = None,
                      stunt_type: Optional[str] = None, shoot_date: Optional[str] = None,
                      limit: int = 100, offset: int = 0):
    return await mcp.get("/scenes", production_id=production_id, status=status, stunt_type=stunt_type,
                         shoot_date=shoot_date, limit=limit, offset=offset)


@app.get("/scenes/{scene_id}", tags=["scenes"])
async def get_scene(scene_id: str, _: CurrentUser, production_id: Optional[str] = None):
    return await mcp.get(f"/scenes/{scene_id}", production_id=production_id)


@app.post("/scenes", status_code=201, tags=["scenes"])
async def create_scene(body: SceneCreate, _: Annotated[User, require("scene:write")]):
    return await mcp.post("/scenes", body_of(body))


@app.put("/scenes/{scene_id}", tags=["scenes"])
async def update_scene(scene_id: str, body: SceneUpdate, user: Annotated[User, require("scene:write")]):
    changes = body_of(body)
    scene = await mcp.put(f"/scenes/{scene_id}", changes)
    await audit(user.id, "scene_changed", scene_id, **changes)
    return scene


@app.delete("/scenes/{scene_id}", tags=["scenes"])
async def delete_scene(scene_id: str, user: Annotated[User, require("scene:write")]):
    """Archives the scene. Its safety history is kept."""
    result = await mcp.delete(f"/scenes/{scene_id}")
    await audit(user.id, "scene_archived", scene_id)
    return result


@app.post("/scenes/batch", status_code=201, tags=["scenes"])
async def create_scenes(body: SceneBatch, user: Annotated[User, require("script:import")]):
    """Save scenes a person has reviewed after script intake. Safety facts are whatever was sent, else unconfirmed."""
    created = []
    for index, scene in enumerate(body.scenes, 1):
        data = {**body_of(scene), "production_id": body.production_id, "script_id": body.script_id}
        if not can(user.role, "scene:write"):  # directors may import scenes but not vouch for safety facts
            for fact in ("stunt_coordinator_assigned", "medic_onset", "crew_signoffs", "equipment_confirmed"):
                data.pop(fact, None)
        data["scene_number"] = data.get("scene_number") or f"SC-{index:03d}"
        record = await mcp.post("/scenes", data)
        created.append(record)
        for name in {c.upper() for c in record["characters"]} - {"ACTION", "ALL", "NARRATOR"}:
            await mcp.post("/actor-profiles", {
                "production_id": body.production_id, "character_name": name, "assigned_scene_ids": [record["id"]],
                "dialogues_by_scene": {record["id"]: [
                    line for line in record["dialogue_script"] if str(line.get("speaker", "")).upper() == name]},
            })
    if body.script_id:
        await mcp.patch(f"/scripts/{body.script_id}",
                        {"status": "parsed", "parsed_at": datetime.now(timezone.utc).isoformat()})
    return {"production_id": body.production_id, "total_created": len(created), "scenes": created}


# ─── Uploads and media ───────────────────────────────────────────────
async def _receive(file: UploadFile, max_bytes: int, suffix: str) -> Path:
    """Copy an upload to a temporary file in pieces, stopping at the size limit."""
    storage.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=storage.MEDIA_DIR, prefix="incoming_") as out:
        path, size = Path(out.name), 0
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                break
            await asyncio.to_thread(out.write, chunk)
    if size > max_bytes or size == 0:
        path.unlink(missing_ok=True)
        raise HTTPException(413 if size else 400, f"The file must be under {max_bytes // 1024 // 1024} MB"
                            if size else "The file is empty")
    return path


@app.get("/media/{path:path}", tags=["media"])
async def get_media(path: str, _: CurrentUser):
    headers = {"Cache-Control": "private, max-age=3600", "Content-Security-Policy": "default-src 'none'; sandbox"}
    if "incoming_" not in path:
        if file := storage.local_path(path):
            return FileResponse(file, headers=headers)
        if storage.GCS_BUCKET and (data := await storage.read_remote(path)) is not None:
            return Response(data, media_type=mimetypes.guess_type(path)[0], headers=headers)
    raise HTTPException(404, "File not found")


@app.get("/media-assets", tags=["media"])
async def list_media_assets(_: CurrentUser, scene_id: Optional[str] = None, type: Optional[AssetType] = None):
    assets = await mcp.get("/media-assets", scene_id=scene_id, type=type)
    return [{**a, "storage_uri": storage.public_uri(a["storage_uri"])} for a in assets]


@app.post("/media-assets/{asset_id}/approve", tags=["media"])
async def approve_media_asset(asset_id: str, user: Annotated[User, require("media:approve")]):
    asset = await mcp.post(f"/media-assets/{asset_id}/approve", {"user_id": user.id})
    await audit(user.id, "media_approved", asset_id)
    return {**asset, "storage_uri": storage.public_uri(asset["storage_uri"])}


# ─── Script intake ───────────────────────────────────────────────────
@app.post("/scripts", status_code=201, tags=["scripts"])
async def create_script(production_id: str, _: Annotated[User, require("script:import")]):
    return await mcp.post("/scripts", {"production_id": production_id})


@app.get("/scripts/{script_id}", tags=["scripts"])
async def get_script(script_id: str, _: CurrentUser):
    script = await mcp.get(f"/scripts/{script_id}")
    return {**script, "source_pdf_uri": storage.public_uri(script["source_pdf_uri"])}


def _read_script(path: Path) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    with path.open("rb") as file:
        is_pdf = file.read(5) == b"%PDF-"
    if not is_pdf:
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise HTTPException(415, "Upload the script as a PDF or a plain text file") from None
    else:
        try:
            content = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        except (PyPdfError, ValueError, KeyError) as error:
            raise HTTPException(422, "This PDF could not be read. It may be damaged or password-protected.") from error
    if len(content.strip()) < 50:
        raise HTTPException(422, "No text was found. If this is a scan, export a PDF with selectable text.")
    return content


@app.post("/scripts/{script_id}/upload", tags=["scripts"])
async def upload_script(script_id: str, user: Annotated[User, require("script:import")], file: UploadFile = File(...),
                        production_id: Optional[str] = None):
    """Upload a screenplay and start extracting scenes. Poll /jobs/{job_id}; its result holds scenes to review."""
    limit_ai(user)
    script = await mcp.get(f"/scripts/{script_id}")
    if production_id and script["production_id"] != production_id:
        raise HTTPException(409, "This script belongs to a different production")
    path = await _receive(file, MAX_PDF_BYTES, ".upload")
    try:
        content = await asyncio.to_thread(_read_script, path)
        extension = "pdf" if path.open("rb").read(5) == b"%PDF-" else "txt"
        uri = await storage.save_file(path, f"scripts/{uuid.uuid4().hex}.{extension}")
    finally:
        path.unlink(missing_ok=True)
    await mcp.patch(f"/scripts/{script_id}", {"status": "uploaded", "source_pdf_uri": uri})

    async def work() -> dict:
        scenes = await script_intake_agent.parse_script(script_id, content)
        return {"script_id": script_id, "production_id": script["production_id"], "scenes": scenes,
                "scenes_created": len(scenes), "status": "review_required"}

    job_id = await start_job("script_intake", user.id, {"script_id": script_id}, work)
    return {"script_id": script_id, "pdf_uri": uri, "job_id": job_id, "status": "parsing"}


# ─── Generation ──────────────────────────────────────────────────────
Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=4000)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class StoryboardRequest(In):
    scene_id: str
    description: Prompt
    n_panels: int = Field(4, ge=1, le=6)
    style_notes: Optional[Annotated[str, StringConstraints(max_length=500)]] = None


class MusicRequest(In):
    scene_id: str
    description: Prompt
    genre: Short = "cinematic"
    intensity: Short = "medium"
    duration_seconds: Optional[int] = Field(None, deprecated="The music model always returns a 30-second clip")


class DialogueLine(In):
    character: Short
    line: Annotated[str, StringConstraints(min_length=1, max_length=1000)]


class DialogueReadRequest(In):
    scene_id: str
    script_id: Optional[str] = None
    dialogue_lines: List[DialogueLine] = Field(min_length=1, max_length=40)


class VfxRequest(In):
    prompt: Prompt


class ScoreRequest(In):
    genre: Short = "action thriller"


@app.post("/generate/storyboard", status_code=202, tags=["generation"])
async def generate_storyboard(body: StoryboardRequest, user: Annotated[User, require("media:generate")]):
    limit_ai(user)
    await mcp.get(f"/scenes/{body.scene_id}")
    job_id = await start_job("storyboard", user.id, body.model_dump(), lambda: storyboard_agent.generate_storyboard(
        body.scene_id, body.description, body.n_panels, body.style_notes))
    return {"job_id": job_id, "status": "pending"}


@app.post("/generate/music", status_code=202, tags=["generation"])
async def generate_music(body: MusicRequest, user: Annotated[User, require("media:generate")]):
    limit_ai(user)
    await mcp.get(f"/scenes/{body.scene_id}")
    params = {"scene_id": body.scene_id, "genre": body.genre, "intensity": body.intensity}
    job_id = await start_job("mood_music", user.id, params, lambda: audio_agent.generate_mood_music(
        body.scene_id, body.description, body.genre, body.intensity))
    return {"job_id": job_id, "status": "pending"}


@app.post("/generate/dialogue-read", tags=["generation"])
async def generate_dialogue_read(body: DialogueReadRequest, user: Annotated[User, require("media:generate")]):
    limit_ai(user)
    await mcp.get(f"/scenes/{body.scene_id}")
    return await audio_agent.generate_dialogue_read(body.scene_id, [line.model_dump() for line in body.dialogue_lines])


@app.get("/jobs", response_model=List[JobOut], tags=["generation"])
async def jobs(user: CurrentUser):
    """Your own jobs, or everyone's for an admin."""
    return await list_jobs(None if can(user.role, "system:view") else user.id)


@app.get("/jobs/{job_id}", response_model=JobOut, tags=["generation"])
async def job_status(job_id: str, user: CurrentUser):
    job = await get_job(job_id)
    if not job or not (job.owner_id == user.id or can(user.role, "system:view")):
        raise HTTPException(404, "Job not found")
    return job


# ─── Dailies ─────────────────────────────────────────────────────────
def _clip(clip: dict) -> dict:
    return {**clip, "video_uri": storage.public_uri(clip["video_uri"]),
            "captions_uri": storage.public_uri(clip["captions_uri"]),
            "score_audio_uri": storage.public_uri(clip["score_audio_uri"]),
            "vfx_concept_uris": [storage.public_uri(u) for u in clip["vfx_concept_uris"] or []]}


@app.get("/dailies", tags=["dailies"])
async def list_dailies(_: CurrentUser, scene_id: Optional[str] = None, production_id: Optional[str] = None):
    return [_clip(c) for c in await mcp.get("/dailies", scene_id=scene_id, production_id=production_id)]


@app.post("/dailies/upload", status_code=202, tags=["dailies"])
async def upload_dailies(scene_id: str, user: Annotated[User, require("dailies:upload")],
                         file: UploadFile = File(...)):
    """Save a take and start its review. The clip is kept and playable even if the review fails."""
    limit_ai(user)
    mime_type = (file.content_type or "").split(";")[0]
    if mime_type not in VIDEO_TYPES:
        raise HTTPException(415, "Upload an MP4, MOV or WebM video")
    await mcp.get(f"/scenes/{scene_id}")
    path = await _receive(file, MAX_VIDEO_BYTES, ".upload")
    name = f"dailies/{uuid.uuid4().hex}.{VIDEO_TYPES[mime_type]}"
    uri = await storage.save_file(path, name)
    clip = await mcp.post("/dailies", {"scene_id": scene_id, "video_uri": uri})

    async def work() -> dict:
        video = path if storage.GCS_BUCKET else storage.MEDIA_DIR / name
        try:
            return await dailies_agent.review_take(clip["id"], scene_id, video, mime_type)
        finally:
            path.unlink(missing_ok=True)

    job_id = await start_job("dailies_review", user.id, {"dailies_id": clip["id"], "scene_id": scene_id}, work)
    return {"dailies_id": clip["id"], "video_uri": uri, "job_id": job_id, "status": "processing"}


@app.post("/dailies/{dailies_id}/generate-vfx", tags=["dailies"])
async def generate_vfx(dailies_id: str, body: VfxRequest, user: Annotated[User, require("media:generate")]):
    limit_ai(user)
    return await storyboard_agent.generate_vfx_concept(dailies_id, body.prompt)


@app.post("/dailies/{dailies_id}/generate-score", tags=["dailies"])
async def generate_score(dailies_id: str, body: ScoreRequest, user: Annotated[User, require("media:generate")]):
    limit_ai(user)
    return await audio_agent.generate_dailies_score(dailies_id, body.genre)


# ─── Cast and rehearsal ──────────────────────────────────────────────
@app.get("/actor-profiles", tags=["rehearsal"])
async def list_actor_profiles(_: CurrentUser, production_id: Optional[str] = None):
    return await mcp.get("/actor-profiles", production_id=production_id)


class RehearsalStart(In):
    scene_id: str


@app.get("/rehearsal-sessions", tags=["rehearsal"])
async def list_rehearsal_sessions(user: CurrentUser, scene_id: Optional[str] = None, actor_id: Optional[str] = None):
    """Your own sessions. Directors and admins can see everyone's."""
    if not can(user.role, "rehearsal:view_all"):
        actor_id = user.id
    return await mcp.get("/rehearsal-sessions", actor_id=actor_id, scene_id=scene_id)


@app.post("/rehearsal-sessions", status_code=201, tags=["rehearsal"])
async def start_rehearsal(body: RehearsalStart, user: CurrentUser):
    return await mcp.post("/rehearsal-sessions", {"scene_id": body.scene_id, "actor_id": user.id})


@app.websocket("/ws/rehearsal/{session_id}")
async def rehearsal_socket(websocket: WebSocket, session_id: str, actor_character: str = Query(max_length=100)):
    """Browser to API: 16 kHz PCM frames, {"type":"text"} and {"type":"end"}. Back: 24 kHz PCM and JSON events."""
    # Browsers send cookies with cross-site WebSockets, so the origin has to be checked here.
    user = await auth.session_user(websocket) if _origin_allowed(websocket.headers.get("origin")) else None
    if not user:
        await websocket.close(4401, "Sign in to continue")
        return
    try:
        session = await mcp.get(f"/rehearsal-sessions/{session_id}")
        scene = await mcp.get(f"/scenes/{session['scene_id']}")
    except DataError:
        session = None
    if not session or session["actor_id"] != user.id or session["ended_at"]:
        await websocket.close(4404, "Session not found")
        return
    await websocket.accept()

    async def incoming():
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes"):
                yield message["bytes"]
            elif message.get("text"):
                try:
                    data = json.loads(message["text"])
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                if data.get("type") == "end":
                    return
                yield data

    async def finish(event: dict) -> None:
        try:
            await websocket.send_json(event)
            await websocket.close()
        except (RuntimeError, WebSocketDisconnect):
            pass  # the actor already closed the page; the session is saved

    try:
        ai_requests.check(user.id)
        ai_requests.hit(user.id)
        transcript = await rehearsal_agent.run_live_session(
            actor_character, scene, incoming(), websocket.send_bytes, websocket.send_json)
    except (ai.AIError, HTTPException) as error:
        await finish({"type": "error", "message": error.detail if isinstance(error, HTTPException) else str(error)})
        return
    notes = None
    try:
        notes = await rehearsal_agent.coaching_notes(actor_character, transcript) if transcript else None
    except ai.AIError:
        logger.warning("rehearsal notes failed; the transcript is still saved")
    await mcp.patch(f"/rehearsal-sessions/{session_id}", {"transcript": transcript, "summary": notes})
    await finish({"type": "session_end", "transcript": transcript, "summary": notes})


# ─── Users ───────────────────────────────────────────────────────────
@app.get("/users", tags=["accounts"], dependencies=[require("user:manage")])
async def list_users():
    return await mcp.get("/users")


@app.post("/users", status_code=201, tags=["accounts"])
async def create_user(body: UserCreate, admin: Annotated[User, require("user:manage")]):
    """Add an account. The person cannot sign in until they get a link from /users/{id}/invite."""
    user = await mcp.post("/users", body_of(body))
    await audit(admin.id, "user_created", user["id"], role=user["role"])
    return user


@app.put("/users/{user_id}", tags=["accounts"])
async def update_user(user_id: str, body: UserUpdate, admin: Annotated[User, require("user:manage")]):
    changes = body_of(body)
    user = await mcp.put(f"/users/{user_id}", changes)
    await audit(admin.id, "user_changed", user_id, **changes)
    return user


@app.delete("/users/{user_id}", tags=["accounts"])
async def delete_user(user_id: str, admin: Annotated[User, require("user:manage")]):
    """Deactivates the account and signs it out. The name stays on past overrides."""
    result = await mcp.delete(f"/users/{user_id}")
    await audit(admin.id, "user_deactivated", user_id)
    return result


# ─── Box-office estimate ─────────────────────────────────────────────
@app.post("/analytics/predict-roi", tags=["analytics"])
async def predict_roi(body: BoxOfficePredictionRequest, _: CurrentUser) -> Any:
    """A rule-of-thumb formula, not a trained model."""
    return boxoffice_predictor.predict(MoviePredictionInput(**body.model_dump()))
