"""
SQLAlchemy ORM models for CineOps Guard.

DATABASE_URL env var controls the backend:
  sqlite+aiosqlite:///./cineops.db   — local dev (default)
  postgresql+asyncpg://...           — Cloud SQL (production)

All tables mirror db/schema.sql exactly.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, date
from typing import List, Optional

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Enum, Float, Integer,
    String, Text, ForeignKey, JSON, ARRAY, func, select, text
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, ARRAY as PG_ARRAY
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, relationship

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "cineops.db").replace("\\", "/")

def _get_database_url() -> str:
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        return env_url

    # Check if BASE_DIR is writable (e.g. local dev)
    test_path = os.path.join(BASE_DIR, ".write_test")
    try:
        with open(test_path, "w") as f:
            f.write("ok")
        os.remove(test_path)
        return f"sqlite+aiosqlite:///{DB_PATH}"
    except Exception:
        # BASE_DIR is read-only (e.g. Cloud Run / Docker container filesystem)
        tmp_db_path = "/tmp/cineops.db"
        if os.path.exists(DB_PATH) and not os.path.exists(tmp_db_path):
            try:
                import shutil
                shutil.copy2(DB_PATH, tmp_db_path)
                print(f"[database.py] Copied seed cineops.db to {tmp_db_path}")
            except Exception as copy_err:
                print(f"[database.py] DB copy notice: {copy_err}")
        return f"sqlite+aiosqlite:///{tmp_db_path}"

DATABASE_URL = _get_database_url()

# SQLite doesn't support ARRAY or UUID natively — use Text as fallback
IS_POSTGRES = DATABASE_URL.startswith("postgresql")


def _uuid_col(primary_key=False, fk=None):
    """Create a UUID column, using native UUID on Postgres, Text on SQLite."""
    if IS_POSTGRES:
        col_type = PG_UUID(as_uuid=True)
    else:
        col_type = String(36)

    if fk:
        return Column(col_type, ForeignKey(fk), primary_key=primary_key)
    return Column(col_type, primary_key=primary_key, default=lambda: str(uuid.uuid4()))


def _array_col(nullable=False):
    """Text-based array column (JSON array string on SQLite, TEXT[] on Postgres)."""
    return Column(JSON, nullable=nullable, default=list)


engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String, unique=True, nullable=False)
    display_name = Column(String, nullable=False)
    role = Column(
        Enum("safety_lead", "ad", "director", "actor", "sound", "admin", name="user_role"),
        nullable=False, default="ad"
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Production(Base):
    __tablename__ = "productions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    owner_id = Column(String(36), ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    scenes = relationship("Scene", back_populates="production", lazy="select", cascade="all, delete-orphan")
    scripts = relationship("Script", back_populates="production", lazy="select", cascade="all, delete-orphan")


class Script(Base):
    __tablename__ = "scripts"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    production_id = Column(String(36), ForeignKey("productions.id"), nullable=False)
    source_pdf_uri = Column(String)
    parsed_at = Column(DateTime(timezone=True))
    status = Column(
        Enum("uploaded", "parsing", "parsed", "failed", name="script_status"),
        nullable=False, default="uploaded"
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    production = relationship("Production", back_populates="scripts")


class SafetyRule(Base):
    __tablename__ = "safety_rules"

    stunt_type = Column(String, primary_key=True)
    requires_stunt_coordinator = Column(Boolean, nullable=False, default=False)
    requires_medic_onset = Column(Boolean, nullable=False, default=False)
    max_wind_speed_kmh = Column(Float, nullable=False, default=100.0)
    min_crew_signoffs = Column(Integer, nullable=False, default=0)
    required_equipment = Column(JSON, nullable=False, default=list)


class Scene(Base):
    __tablename__ = "scenes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    production_id = Column(String(36), ForeignKey("productions.id"), nullable=False)
    script_id = Column(String(36), ForeignKey("scripts.id"))
    scene_number = Column(String, nullable=False)
    header = Column(String, default="")
    description = Column(Text, default="")
    stunt_type = Column(String, default="practical_effect")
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
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    production = relationship("Production", back_populates="scenes")
    compliance_checks = relationship(
        "ComplianceCheck", back_populates="scene",
        order_by="ComplianceCheck.created_at.desc()", lazy="select",
        cascade="all, delete-orphan"
    )
    safety_budgets = relationship("SafetyBudget", back_populates="scene", cascade="all, delete-orphan")
    media_assets = relationship("MediaAsset", back_populates="scene", cascade="all, delete-orphan")


class SafetyBudget(Base):
    __tablename__ = "safety_budgets"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False)
    category = Column(String, nullable=False)
    allocated_amount = Column(Float, nullable=False)
    spent_amount = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    scene = relationship("Scene", back_populates="safety_budgets")


class ActorProfile(Base):
    __tablename__ = "actor_profiles"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    production_id = Column(String(36), ForeignKey("productions.id"), nullable=False)
    character_name = Column(String, nullable=False)
    actor_name = Column(String, default="Unassigned")
    bio_notes = Column(Text, default="")
    assigned_scene_ids = Column(JSON, default=list)
    dialogues_by_scene = Column(JSON, default=dict)
    rehearsal_stats = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ComplianceCheck(Base):
    __tablename__ = "compliance_checks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False)
    status = Column(
        Enum("approved", "blocked", name="compliance_status"), nullable=False
    )
    violations = Column(JSON, default=list)
    checked_by_agent = Column(String, nullable=False)
    grafana_pushed = Column(Boolean, default=False)
    overridden_by_user_id = Column(String(36), ForeignKey("users.id"))
    override_reason = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    scene = relationship("Scene", back_populates="compliance_checks")


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False)
    type = Column(
        Enum("storyboard_panel", "mood_music", "dialogue_read", name="asset_type"),
        nullable=False
    )
    storage_uri = Column(String, nullable=False)
    generated_by_agent = Column(String, nullable=False)
    prompt_used = Column(Text)
    approved = Column(Boolean, default=False)
    approved_by_user_id = Column(String(36), ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    scene = relationship("Scene", back_populates="media_assets")


class RehearsalSession(Base):
    __tablename__ = "rehearsal_sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    transcript_uri = Column(String)
    summary = Column(Text)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    ended_at = Column(DateTime(timezone=True))


class Dailies(Base):
    __tablename__ = "dailies"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scene_id = Column(String(36), ForeignKey("scenes.id"), nullable=False)
    video_uri = Column(String, nullable=False)
    transcript = Column(JSON)
    captions_uri = Column(String)
    sentiment_flags = Column(JSON)
    caption_metadata = Column(JSON)
    safety_hazard_flags = Column(JSON)
    vfx_concept_uris = Column(JSON, default=list)
    score_audio_uri = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


def _ensure_demo_media_files_exist():
    import io, os, math, struct, wave
    from pathlib import Path
    media_dir = Path("media")
    media_dir.mkdir(parents=True, exist_ok=True)
    
    prompts = [
        "EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Motorcycle high-speed pursuit weaving between black SUVs",
        "EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Close-up Arjun helmet smiling under visor, engine roars",
        "EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Motorcycle ducking under barrier sparks flying from guardrail",
        "EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Airborne motorcycle landing clean on highway, accelerating hard",
    ]
    
    for i, prompt in enumerate(prompts):
        img_path = media_dir / f"sb_panel_scene1_{i}.png"
        if not img_path.exists():
            try:
                from agent.agents.storyboard_agent import _placeholder_panels
                img_bytes_list = _placeholder_panels(prompt, 1)
                if img_bytes_list:
                    img_path.write_bytes(img_bytes_list[0])
            except Exception as e:
                print(f"[init_db] Storyboard file creation notice: {e}")
                
    audio_path_wav = media_dir / "mood_music_scene1.wav"
    audio_path_mp3 = media_dir / "mood_music_scene1.mp3"
    if not audio_path_wav.exists() or not audio_path_mp3.exists():
        try:
            sample_rate = 22050
            duration_sec = 6
            buf = io.BytesIO()
            with wave.open(buf, 'w') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sample_rate)
                for i in range(sample_rate * duration_sec):
                    t = i / float(sample_rate)
                    freq = 140.0 + 10.0 * math.sin(2 * math.pi * 0.8 * t)
                    sample = 0.35 * math.sin(2 * math.pi * freq * t) + 0.15 * math.sin(2 * math.pi * (freq * 1.5) * t)
                    envelope = min(1.0, t / 0.4) * min(1.0, (duration_sec - t) / 0.4)
                    val = int(sample * envelope * 32767)
                    w.writeframes(struct.pack('<h', max(-32768, min(32767, val))))
            wav_data = buf.getvalue()
            if not audio_path_wav.exists():
                audio_path_wav.write_bytes(wav_data)
            if not audio_path_mp3.exists():
                audio_path_mp3.write_bytes(wav_data)
        except Exception as e:
            print(f"[init_db] Audio file creation notice: {e}")


async def init_db():
    """Create all tables (idempotent) and seed sample Dailies data if empty."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Auto-migrate SQLite schema if columns were added after initial table creation
        for col, col_type in [
            ("caption_metadata", "JSON"),
            ("safety_hazard_flags", "JSON"),
            ("vfx_concept_uris", "JSON"),
            ("score_audio_uri", "TEXT"),
        ]:
            try:
                await conn.execute(text(f"ALTER TABLE dailies ADD COLUMN {col} {col_type}"))
            except Exception:
                pass

        for col, col_type in [
            ("risk_rating", "TEXT"),
            ("header", "TEXT"),
            ("description", "TEXT"),
        ]:
            try:
                await conn.execute(text(f"ALTER TABLE scenes ADD COLUMN {col} {col_type}"))
            except Exception:
                pass

    async with AsyncSession(engine) as db:
        try:
            # Check if OPERATION AGNI (2026 Demo) exists
            p_res = await db.execute(select(Production).where(Production.name.ilike("%OPERATION AGNI%")))
            prod = p_res.scalars().first()
            if not prod:
                prod = Production(id="prod-agni-2026", name="OPERATION AGNI (2026 Demo)")
                db.add(prod)
                await db.commit()
                prod_id = "prod-agni-2026"
            else:
                prod_id = prod.id

            # Check if script exists
            s_res = await db.execute(select(Script).where(Script.production_id == prod_id))
            script = s_res.scalars().first()
            if not script:
                script = Script(
                    id="script-agni-2026",
                    production_id=prod_id,
                    source_pdf_uri="builtin://operation_agni_screenplay.txt",
                    status="parsed"
                )
                db.add(script)
                await db.commit()
                script_id = "script-agni-2026"
            else:
                script_id = script.id

            # Seed scenes if empty for this production
            sc_res = await db.execute(select(Scene).where(Scene.production_id == prod_id))
            existing_scenes = sc_res.scalars().all()
            if not existing_scenes:

                scenes_data = [
                    {
                        "id": "scene-agni-001",
                        "scene_number": "SCENE 1",
                        "header": "EXT. JAIPUR HIGHWAY NH-48 — NIGHT",
                        "description": "A three-vehicle high-speed motorcycle chase cuts through the midnight highway. ARJUN leaps his CBR at 140 km/h between two speeding black SUVs, weaving with inches to spare.",
                        "stunt_type": "vehicle_chase",
                        "location": "JAIPUR HIGHWAY NH-48",
                        "stunt_coordinator_assigned": True,
                        "medic_onset": True,
                        "crew_signoffs": 2,
                        "forecast_wind_kmh": 14.5,
                        "equipment_confirmed": ["Motorcycle Rig", "High-speed Pursuit Camera Car", "Impact Padding"],
                        "characters": ["ARJUN", "PRIYA", "VIKRAM"],
                        "dialogue_script": [
                            {"speaker": "ARJUN", "text": "Priya — they hit the junction! Cut them off NOW!"},
                            {"speaker": "PRIYA", "text": "On it — ETA forty seconds. Don't do anything stupid, Arjun!"},
                            {"speaker": "ARJUN", "text": "Stupid is my speciality."},
                            {"speaker": "VIKRAM", "text": "He won't survive the bridge."}
                        ]
                    },
                    {
                        "id": "scene-agni-002",
                        "scene_number": "SCENE 2",
                        "header": "INT. UNDERGROUND VAULT — DAY",
                        "description": "A massive steel vault door stands sealed. PRIYA examines a holographic lock panel. ARJUN plants a shaped charge near the hinges. Controlled pyrotechnic blast buckles door outward.",
                        "stunt_type": "pyrotechnics",
                        "location": "UNDERGROUND VAULT",
                        "stunt_coordinator_assigned": True,
                        "medic_onset": True,
                        "crew_signoffs": 3,
                        "forecast_wind_kmh": 0.0,
                        "equipment_confirmed": ["Pyrotechnic Charges", "Face Shields", "CO2 Extinguishers"],
                        "characters": ["PRIYA", "ARJUN", "VIKRAM"],
                        "dialogue_script": [
                            {"speaker": "PRIYA", "text": "Explosive residue signature matches the Agni Protocol file. This is it."},
                            {"speaker": "ARJUN", "text": "Thirty seconds. Everyone back."},
                            {"speaker": "PRIYA", "text": "Confirmed — the hard drives are here. We're copying now."},
                            {"speaker": "VIKRAM", "text": "I've been expecting you."}
                        ]
                    },
                    {
                        "id": "scene-agni-003",
                        "scene_number": "SCENE 3",
                        "header": "EXT. ROOFTOP — DAWN",
                        "description": "ARJUN stands at the building's edge, 40 floors up. VIKRAM approaches behind him. ARJUN LEAPS from the rooftop — freefall for two seconds, safety line catches, crashes through skylight.",
                        "stunt_type": "high_fall",
                        "location": "ROOFTOP",
                        "stunt_coordinator_assigned": True,
                        "medic_onset": False,
                        "crew_signoffs": 0,
                        "forecast_wind_kmh": 32.0,
                        "equipment_confirmed": ["Harness Rig", "Deceleration Cable"],
                        "characters": ["VIKRAM", "ARJUN", "PRIYA"],
                        "dialogue_script": [
                            {"speaker": "VIKRAM", "text": "It's over, Arjun. You have nowhere to go."},
                            {"speaker": "ARJUN", "text": "I have one place."},
                            {"speaker": "PRIYA", "text": "Arjun?! Report!"},
                            {"speaker": "ARJUN", "text": "Still here. Barely."}
                        ]
                    },
                    {
                        "id": "scene-agni-004",
                        "scene_number": "SCENE 4",
                        "header": "INT. HOSPITAL CORRIDOR — DAY",
                        "description": "ARJUN walks through a crowded corridor, arm in a sling. PRIYA falls into step beside him. Emotional character interaction without stunt hazards.",
                        "stunt_type": "none",
                        "location": "HOSPITAL CORRIDOR",
                        "stunt_coordinator_assigned": False,
                        "medic_onset": False,
                        "crew_signoffs": 1,
                        "forecast_wind_kmh": 0.0,
                        "equipment_confirmed": [],
                        "characters": ["PRIYA", "ARJUN"],
                        "dialogue_script": [
                            {"speaker": "PRIYA", "text": "You don't have to keep doing this alone, you know."},
                            {"speaker": "ARJUN", "text": "After Agni... I don't know what else I know how to do."},
                            {"speaker": "PRIYA", "text": "Then let me show you."}
                        ]
                    },
                    {
                        "id": "scene-agni-005",
                        "scene_number": "SCENE 5",
                        "header": "EXT. RIVER GORGE — EVENING",
                        "description": "ARJUN dives into the roaring river gorge to rescue a trapped witness. Submerged fighting current. Safety divers staged 10m downstream.",
                        "stunt_type": "water_stunt",
                        "location": "RIVER GORGE",
                        "stunt_coordinator_assigned": True,
                        "medic_onset": True,
                        "crew_signoffs": 2,
                        "forecast_wind_kmh": 10.0,
                        "equipment_confirmed": ["Safety Divers", "Rescue Flotation Line", "Thermal Blankets"],
                        "characters": ["VIKRAM", "ARJUN"],
                        "dialogue_script": [
                            {"speaker": "VIKRAM", "text": "The river always wins."},
                            {"speaker": "ARJUN", "text": "Not. Today."}
                        ]
                    },
                    {
                        "id": "scene-agni-006",
                        "scene_number": "SCENE 6",
                        "header": "INT. BAR — NIGHT",
                        "description": "Tense standoff inside a roadside dhaba. Practical stunt combat choreography — chairs fly, breakaway glass bottles shatter, stunt table collapses.",
                        "stunt_type": "practical_effect",
                        "location": "BAR DHABA",
                        "stunt_coordinator_assigned": True,
                        "medic_onset": True,
                        "crew_signoffs": 2,
                        "forecast_wind_kmh": 0.0,
                        "equipment_confirmed": ["Breakaway Glass", "Stunt Tables", "Floor Mats"],
                        "characters": ["THUG LEADER", "ARJUN", "PRIYA"],
                        "dialogue_script": [
                            {"speaker": "THUG LEADER", "text": "This ends tonight, cop."},
                            {"speaker": "ARJUN", "text": "Agreed."},
                            {"speaker": "PRIYA", "text": "You couldn't just talk to them?"},
                            {"speaker": "ARJUN", "text": "I did. This was the conversation."}
                        ]
                    }
                ]
                for sc_dict in scenes_data:
                    sc = Scene(production_id=prod_id, script_id=script_id, **sc_dict)
                    db.add(sc)
                await db.commit()

            # Refresh scenes (store scene_number -> string ID map)
            sc_res = await db.execute(select(Scene).where(Scene.production_id == prod_id))
            all_scenes = {sc.scene_number: sc.id for sc in sc_res.scalars().all()}

            # Seed compliance checks if empty
            chk_res = await db.execute(select(ComplianceCheck))
            if not chk_res.scalars().first():
                checks = [
                    ComplianceCheck(
                        scene_id=all_scenes["SCENE 1"],
                        status="approved",
                        violations=[],
                        checked_by_agent="ComplianceAgent_v2",
                        grafana_pushed=True,
                    ),
                    ComplianceCheck(
                        scene_id=all_scenes["SCENE 2"],
                        status="approved",
                        violations=[],
                        checked_by_agent="ComplianceAgent_v2",
                        grafana_pushed=True,
                    ),
                    ComplianceCheck(
                        scene_id=all_scenes["SCENE 3"],
                        status="blocked",
                        violations=[
                            "HIGH FALL HAZARD: Wind speed 32.0 km/h exceeds maximum safety limit of 25.0 km/h",
                            "MISSING SIGN-OFFS: Requires at least 2 crew signoffs (current: 0)",
                            "MEDICAL SAFETY: On-set medic not confirmed for 40-floor rooftop jump"
                        ],
                        checked_by_agent="ComplianceAgent_v2",
                        grafana_pushed=True,
                    ),
                    ComplianceCheck(
                        scene_id=all_scenes["SCENE 4"],
                        status="approved",
                        violations=[],
                        checked_by_agent="ComplianceAgent_v2",
                        grafana_pushed=True,
                    ),
                    ComplianceCheck(
                        scene_id=all_scenes["SCENE 5"],
                        status="approved",
                        violations=[],
                        checked_by_agent="ComplianceAgent_v2",
                        grafana_pushed=True,
                    ),
                    ComplianceCheck(
                        scene_id=all_scenes["SCENE 6"],
                        status="approved",
                        violations=[],
                        checked_by_agent="ComplianceAgent_v2",
                        grafana_pushed=True,
                    ),
                ]
                for c in checks:
                    db.add(c)
                await db.commit()

            # Seed actor profiles if empty
            act_res = await db.execute(select(ActorProfile).where(ActorProfile.production_id == prod_id))
            if not act_res.scalars().first():
                actors = [
                    ActorProfile(
                        production_id=prod_id,
                        character_name="ARJUN",
                        actor_name="Arjun Kumar",
                        bio_notes="Elite task-force operative. Specialist in high-speed pursuit & hand-to-hand combat.",
                        assigned_scene_ids=[all_scenes[s] for s in all_scenes if s in ("SCENE 1", "SCENE 2", "SCENE 3", "SCENE 4", "SCENE 5", "SCENE 6")],
                        dialogues_by_scene={
                            all_scenes["SCENE 1"]: [
                                {"speaker": "ARJUN", "text": "Priya — they hit the junction! Cut them off NOW!"},
                                {"speaker": "ARJUN", "text": "Stupid is my speciality."}
                            ]
                        }
                    ),
                    ActorProfile(
                        production_id=prod_id,
                        character_name="PRIYA",
                        actor_name="Priya Sharma",
                        bio_notes="Tech intelligence specialist & tactical ops liaison.",
                        assigned_scene_ids=[all_scenes[s] for s in all_scenes if s in ("SCENE 1", "SCENE 2", "SCENE 3", "SCENE 4", "SCENE 6")],
                        dialogues_by_scene={}
                    ),
                    ActorProfile(
                        production_id=prod_id,
                        character_name="VIKRAM",
                        actor_name="Vikram Rathore",
                        bio_notes="Antagonist commander. Ex-military officer.",
                        assigned_scene_ids=[all_scenes[s] for s in all_scenes if s in ("SCENE 1", "SCENE 2", "SCENE 3", "SCENE 5")],
                        dialogues_by_scene={}
                    ),
                ]
                for a in actors:
                    db.add(a)
                await db.commit()

            # Ensure physical media files (.png, .mp3, .wav) exist on disk for demo project
            _ensure_demo_media_files_exist()

            # Seed MediaAssets if empty for SCENE 1
            ma_res = await db.execute(select(MediaAsset).where(MediaAsset.scene_id == all_scenes["SCENE 1"]))
            if not ma_res.scalars().first():
                assets = [
                    MediaAsset(
                        scene_id=all_scenes["SCENE 1"],
                        type="storyboard_panel",
                        storage_uri="/media/sb_panel_scene1_0.png",
                        generated_by_agent="StoryboardAgent",
                        prompt_used="EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Motorcycle high-speed pursuit weaving between black SUVs",
                        approved=True
                    ),
                    MediaAsset(
                        scene_id=all_scenes["SCENE 1"],
                        type="storyboard_panel",
                        storage_uri="/media/sb_panel_scene1_1.png",
                        generated_by_agent="StoryboardAgent",
                        prompt_used="EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Close-up Arjun helmet smiling under visor, engine roars",
                        approved=True
                    ),
                    MediaAsset(
                        scene_id=all_scenes["SCENE 1"],
                        type="storyboard_panel",
                        storage_uri="/media/sb_panel_scene1_2.png",
                        generated_by_agent="StoryboardAgent",
                        prompt_used="EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Motorcycle ducking under barrier sparks flying from guardrail",
                        approved=True
                    ),
                    MediaAsset(
                        scene_id=all_scenes["SCENE 1"],
                        type="storyboard_panel",
                        storage_uri="/media/sb_panel_scene1_3.png",
                        generated_by_agent="StoryboardAgent",
                        prompt_used="EXT. JAIPUR HIGHWAY NH-48 — NIGHT: Airborne motorcycle landing clean on highway, accelerating hard",
                        approved=True
                    ),
                    MediaAsset(
                        scene_id=all_scenes["SCENE 1"],
                        type="mood_music",
                        storage_uri="/media/mood_music_scene1.mp3",
                        generated_by_agent="AudioAgent",
                        prompt_used="Cinematic high-tension thriller score with driving electronic percussion and brass swells",
                        approved=True
                    ),
                ]
                for ast in assets:
                    db.add(ast)
                await db.commit()

            # Seed Dailies if empty
            d_res = await db.execute(select(Dailies))
            if not d_res.scalars().first():
                sc1_id = all_scenes["SCENE 1"]
                d1 = Dailies(
                    id="dailies-agni-01",
                    scene_id=sc1_id,
                    video_uri="http://commondatastorage.googleapis.com/gtv-videos-bucket/sample/TearsOfSteel.mp4",
                    transcript=[
                        {"timestamp": "0:02", "speaker": "ARJUN", "text": "Move! We've got 90 seconds before Metro PD locks down the highway!"},
                        {"timestamp": "0:10", "speaker": "PRIYA", "text": "Main junction is sealed — cut through the underpass NOW!"},
                        {"timestamp": "0:18", "speaker": "ARJUN", "text": "Hold on tight. This is going to be very, very close."},
                        {"timestamp": "0:24", "speaker": "VIKRAM", "text": "He won't make it past the barrier at that speed."},
                        {"timestamp": "0:31", "speaker": "ARJUN", "text": "Stupid is my speciality."}
                    ],
                    caption_metadata={
                        "summary": "High-speed motorcycle pursuit sequence on NH-48 highway at night. ARJUN executes a split-lane weave between two black SUVs at 140 km/h.",
                        "camera_techniques": ["Handheld Tracking Shot", "Dutch Angle", "Low-Angle Hero Shot", "Dynamic Zoom-In"],
                        "lighting": "Practical headlight rigs, high-contrast sodium vapour highway lighting, lens flare",
                        "tags": ["Action", "Night Chase", "Motorcycle Stunt", "Highway", "Practical Stunt"],
                        "director_take_score": 94
                    },
                    safety_hazard_flags=[
                        {
                            "timestamp": "0:14",
                            "hazard": "Stunt rider was 0.3m outside cleared safety corridor during split-lane weave",
                            "severity": "medium",
                            "recommended_action": "Widen traffic control zone by 1m on passenger side before Take 2"
                        },
                        {
                            "timestamp": "0:28",
                            "hazard": "Barrier jump — approach angle deviated 8 degrees from rehearsed trajectory",
                            "severity": "low",
                            "recommended_action": "Review stunt coordinator blocking notes before next take"
                        }
                    ],
                    sentiment_flags=[
                        {
                            "timestamp": "0:31",
                            "script_tone": "Reckless Bravado",
                            "delivered_tone": "Calm Understatement",
                            "severity": "low"
                        }
                    ],
                    vfx_concept_uris=["/media/vfx_sample1.png"],
                    score_audio_uri="/media/mood_music_scene1.mp3"
                )
                db.add(d1)
                await db.commit()

            # Seed User + RehearsalSession if empty
            u_res = await db.execute(select(User).where(User.email == "arjun.kumar@demo.cineops"))
            demo_user = u_res.scalars().first()
            if not demo_user:
                demo_user = User(
                    id="user-arjun-lead",
                    email="arjun.kumar@demo.cineops",
                    display_name="Arjun Kumar (Lead Actor)",
                    role="actor"
                )
                db.add(demo_user)
                await db.commit()
                demo_user_id = "user-arjun-lead"
            else:
                demo_user_id = demo_user.id

            reh_res = await db.execute(select(RehearsalSession))
            if not reh_res.scalars().first():
                r_session = RehearsalSession(
                    id="rehearsal-session-001",
                    scene_id=all_scenes["SCENE 1"],
                    actor_id=demo_user_id,
                    summary=(
                        "Arjun Kumar delivered a strong take on the opening motorcycle chase sequence. "
                        "Emotional beats on lines 'Stupid is my speciality' and 'Still here. Barely.' were "
                        "particularly effective — excellent physicality conveyed through vocal restraint. "
                        "Recommend slightly faster delivery on opening radio exchange. (5/5)"
                    ),
                    ended_at=datetime.utcnow()
                )
                db.add(r_session)
                await db.commit()

            print("[init_db] ✓ Fully seeded OPERATION AGNI (2026 Demo) project into database")
        except Exception as seed_err:
            print(f"[init_db] Seed error: {seed_err}")
            raise seed_err




