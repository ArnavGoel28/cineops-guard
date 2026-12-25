"""
Database models, engine and startup for CineOps Guard.

DATABASE_URL selects the backend:
  sqlite+aiosqlite:///./cineops.db   local default
  postgresql+asyncpg://...           production (Cloud SQL)

The schema is owned by the Alembic migrations in db/migrations. Change a model
here and add a migration there; startup applies whatever is missing.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    JSON, Boolean, Column, Date, DateTime, Enum, Float, ForeignKey, Integer, String, Text,
    event, func, select, update,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

logger = logging.getLogger("cineops.db")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "agent" / "data"
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite+aiosqlite:///{(BASE_DIR / 'cineops.db').as_posix()}"

ROLES = ("safety_lead", "ad", "director", "actor", "sound", "admin")

engine = create_async_engine(DATABASE_URL, pool_pre_ping=not DATABASE_URL.startswith("sqlite"))
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """SQLite drops the timezone; everything stored is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


def _id():
    return Column(String(36), primary_key=True, default=new_id)


def _created_at():
    # Python-side default: SQLite's CURRENT_TIMESTAMP only has one-second resolution, which is too
    # coarse to tell which of two compliance checks is the latest.
    return Column(DateTime(timezone=True), default=utcnow, server_default=func.now())


# ─── People and access ───────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id = _id()
    email = Column(String, unique=True, nullable=False)
    display_name = Column(String, nullable=False)
    role = Column(Enum(*ROLES, name="user_role"), nullable=False, default="ad")
    password_hash = Column(String)
    google_sub = Column(String)
    email_verified_at = Column(DateTime(timezone=True))
    disabled_at = Column(DateTime(timezone=True))
    created_at = _created_at()


class AuthSession(Base):
    """A signed-in browser. The id is the SHA-256 of the cookie, so a database leak yields no logins."""
    __tablename__ = "auth_sessions"

    id = Column(String(64), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=False)
    created_at = _created_at()


class AuthToken(Base):
    """One-time link for setting a password. The id is the SHA-256 of the token in the link."""
    __tablename__ = "auth_tokens"

    id = Column(String(64), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    emailed = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = _created_at()


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = _id()
    user_id = Column(String(36), ForeignKey("users.id"))
    action = Column(String, nullable=False)
    target_id = Column(String)
    detail = Column(JSON)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)


# ─── Productions and scenes ──────────────────────────────────────────
class Production(Base):
    __tablename__ = "productions"

    id = _id()
    name = Column(String, nullable=False)
    owner_id = Column(String(36), ForeignKey("users.id"))
    archived_at = Column(DateTime(timezone=True))
    created_at = _created_at()


class Script(Base):
    __tablename__ = "scripts"

    id = _id()
    production_id = Column(String(36), ForeignKey("productions.id"), nullable=False, index=True)
    source_pdf_uri = Column(String)
    parsed_at = Column(DateTime(timezone=True))
    status = Column(
        Enum("uploaded", "parsing", "parsed", "failed", name="script_status"),
        nullable=False, default="uploaded",
    )
    created_at = _created_at()


class SafetyRule(Base):
    __tablename__ = "safety_rules"

    stunt_type = Column(String, primary_key=True)
    requires_stunt_coordinator = Column(Boolean, nullable=False, default=False)
    requires_medic_onset = Column(Boolean, nullable=False, default=False)
    max_wind_speed_kmh = Column(Float, nullable=False, default=100.0)
    min_crew_signoffs = Column(Integer, nullable=False, default=0)
    required_equipment = Column(JSON, nullable=False, default=list)
    updated_at = Column(DateTime(timezone=True))


class Scene(Base):
    __tablename__ = "scenes"

    id = _id()
    production_id = Column(String(36), ForeignKey("productions.id"), nullable=False, index=True)
    script_id = Column(String(36), ForeignKey("scripts.id"))
    scene_number = Column(String, nullable=False)
    header = Column(String, default="")
    description = Column(Text, default="")
    stunt_type = Column(String, default="unclassified")
    location = Column(String, default="")
    shoot_date = Column(Date)
    forecast_wind_kmh = Column(Float)
    stunt_coordinator_assigned = Column(Boolean, default=False)
    medic_onset = Column(Boolean, default=False)
    crew_signoffs = Column(Integer, default=0)
    equipment_confirmed = Column(JSON, default=list)
    characters = Column(JSON, default=list)
    dialogue_script = Column(JSON, default=list)
    risk_rating = Column(String)
    # When a fact the safety check reads last changed. An older check no longer counts.
    safety_changed_at = Column(DateTime(timezone=True))
    archived_at = Column(DateTime(timezone=True))
    created_at = _created_at()


class ActorProfile(Base):
    __tablename__ = "actor_profiles"

    id = _id()
    production_id = Column(String(36), ForeignKey("productions.id"), nullable=False, index=True)
    character_name = Column(String, nullable=False)
    actor_name = Column(String, default="Unassigned")
    bio_notes = Column(Text, default="")
    assigned_scene_ids = Column(JSON, default=list)
    dialogues_by_scene = Column(JSON, default=dict)
    rehearsal_stats = Column(JSON, default=dict)
    created_at = _created_at()


class ComplianceCheck(Base):
    """Append-only: rows are never edited or deleted, except to record Grafana delivery."""
    __tablename__ = "compliance_checks"

    id = _id()
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False, index=True)
    status = Column(Enum("approved", "blocked", name="compliance_status"), nullable=False)
    violations = Column(JSON, default=list)
    checked_by_agent = Column(String, nullable=False)
    requested_by_user_id = Column(String(36))
    grafana_pushed = Column(Boolean, default=False)
    overridden_by_user_id = Column(String(36), ForeignKey("users.id"))
    override_reason = Column(Text)
    created_at = _created_at()


# ─── Generated and uploaded media ────────────────────────────────────
class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = _id()
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False, index=True)
    type = Column(Enum("storyboard_panel", "mood_music", "dialogue_read", name="asset_type"), nullable=False)
    storage_uri = Column(String, nullable=False)
    generated_by_agent = Column(String, nullable=False)
    prompt_used = Column(Text)
    approved = Column(Boolean, default=False)
    approved_by_user_id = Column(String(36), ForeignKey("users.id"))
    created_at = _created_at()


class RehearsalSession(Base):
    __tablename__ = "rehearsal_sessions"

    id = _id()
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False, index=True)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    transcript_uri = Column(String)
    transcript = Column(Text)
    summary = Column(Text)
    started_at = _created_at()
    ended_at = Column(DateTime(timezone=True))


class Dailies(Base):
    __tablename__ = "dailies"

    id = _id()
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False, index=True)
    video_uri = Column(String, nullable=False)
    transcript = Column(JSON)
    captions_uri = Column(String)
    sentiment_flags = Column(JSON)
    caption_metadata = Column(JSON)
    safety_hazard_flags = Column(JSON)
    vfx_concept_uris = Column(JSON, default=list)
    score_audio_uri = Column(String)
    created_at = _created_at()


# ─── Background jobs and assistant ───────────────────────────────────
class Job(Base):
    __tablename__ = "jobs"

    id = _id()
    type = Column(String, nullable=False)
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String, nullable=False, default="pending")
    params = Column(JSON)
    result = Column(JSON)
    error = Column(Text)
    created_at = _created_at()
    completed_at = Column(DateTime(timezone=True))


class ChatThread(Base):
    __tablename__ = "chat_threads"

    id = _id()
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    production_id = Column(String(36), ForeignKey("productions.id"))
    title = Column(String, nullable=False)
    created_at = _created_at()


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = _id()
    thread_id = Column(String(36), ForeignKey("chat_threads.id"), nullable=False, index=True)
    role = Column(String, nullable=False)  # "user" | "assistant"
    content = Column(Text, nullable=False)
    created_at = _created_at()


class ChatAction(Base):
    """Something the assistant proposed. It only runs when the same person confirms it."""
    __tablename__ = "chat_actions"

    id = _id()
    thread_id = Column(String(36), ForeignKey("chat_threads.id"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    kind = Column(String, nullable=False)
    params = Column(JSON, nullable=False)
    summary = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="pending")  # pending | done | declined | failed
    result = Column(JSON)
    created_at = _created_at()


# ─── Startup ─────────────────────────────────────────────────────────
def _upgrade(connection) -> None:
    from alembic import command
    from alembic.config import Config

    config = Config()
    config.set_main_option("script_location", str(BASE_DIR / "db" / "migrations"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def init_db() -> None:
    """Apply migrations, add the default safety rules to an empty database, close interrupted jobs."""
    if DATABASE_URL.startswith("sqlite") and os.getenv("K_SERVICE"):
        logger.warning("SQLite on Cloud Run is lost on every restart. Set DATABASE_URL to PostgreSQL.")

    async with engine.connect() as connection:
        # Rebuilding a SQLite table needs foreign keys off, which only works outside a transaction.
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:
            await connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            await connection.commit()
        await connection.run_sync(_upgrade)
        await connection.commit()
        if sqlite:
            await connection.exec_driver_sql("PRAGMA foreign_keys=ON")

    async with AsyncSessionLocal() as db:
        if not (await db.execute(select(SafetyRule).limit(1))).first():
            rules = json.loads((DATA_DIR / "safety_rules.json").read_text(encoding="utf-8"))["stunt_types"]
            db.add_all(SafetyRule(stunt_type=name, **rule) for name, rule in rules.items())
        # Jobs run inside one server process, so anything unfinished at startup was cut off.
        await db.execute(
            update(Job).where(Job.status.in_(("pending", "running")))
            .values(status="failed", error="The server restarted before this finished. Please try again.",
                    completed_at=utcnow())
        )
        await db.commit()
