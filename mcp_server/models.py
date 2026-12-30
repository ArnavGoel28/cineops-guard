"""Request and response models shared by the API gateway and the data service."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from .database import as_utc

Role = Literal["safety_lead", "ad", "director", "actor", "sound", "admin"]
CheckStatus = Literal["approved", "blocked"]
SceneStatus = Literal["approved", "blocked", "unchecked"]
AssetType = Literal["storyboard_panel", "mood_music", "dialogue_read"]

# SQLite returns naive datetimes; without an offset a browser would read them as local time.
Utc = Annotated[datetime, AfterValidator(as_utc)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(max_length=20_000)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]
# Rows written before these columns had defaults hold NULL.
StrList = Annotated[List[str], BeforeValidator(lambda v: v or [])]
AnyList = Annotated[List[Any], BeforeValidator(lambda v: v or [])]
AnyDict = Annotated[dict, BeforeValidator(lambda v: v or {})]
Str = Annotated[str, BeforeValidator(lambda v: v or "")]
Flag = Annotated[bool, BeforeValidator(bool)]
Count = Annotated[int, BeforeValidator(lambda v: v or 0)]
Wind = Annotated[float, Field(ge=0, le=500, allow_inf_nan=False)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    """A misspelled safety field must be an error, not silently ignored."""
    model_config = ConfigDict(extra="forbid")


# ─── Safety rules ────────────────────────────────────────────────────
class SafetyRuleOut(Out):
    stunt_type: str
    requires_stunt_coordinator: bool
    requires_medic_onset: bool
    max_wind_speed_kmh: float
    min_crew_signoffs: int
    required_equipment: List[str]


class SafetyRuleCreate(In):
    stunt_type: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z][a-z0-9_]{1,49}$")]
    requires_stunt_coordinator: bool = True
    requires_medic_onset: bool = True
    max_wind_speed_kmh: Wind = 30.0
    min_crew_signoffs: int = Field(2, ge=0, le=50)
    required_equipment: List[Name] = []


class SafetyRuleUpdate(In):
    requires_stunt_coordinator: Optional[bool] = None
    requires_medic_onset: Optional[bool] = None
    max_wind_speed_kmh: Optional[Wind] = None
    min_crew_signoffs: Optional[int] = Field(None, ge=0, le=50)
    required_equipment: Optional[List[Name]] = None


# ─── Scenes ──────────────────────────────────────────────────────────
class SceneOut(Out):
    id: str
    production_id: str
    script_id: Optional[str]
    scene_number: str
    header: Str = ""
    description: Str
    stunt_type: Str
    location: Str
    shoot_date: Optional[date]
    forecast_wind_kmh: Optional[float]
    stunt_coordinator_assigned: Flag
    medic_onset: Flag
    crew_signoffs: Count
    equipment_confirmed: StrList
    characters: StrList = []
    dialogue_script: AnyList = []
    risk_rating: Optional[str] = None
    created_at: Utc
    # From the latest check, and only while the facts it was based on still hold.
    latest_compliance_status: Optional[CheckStatus] = None
    latest_check_id: Optional[str] = None
    latest_violations: List[str] = []
    last_checked_at: Optional[Utc] = None
    check_outdated: bool = False


class SceneFields(In):
    header: Optional[Annotated[str, StringConstraints(max_length=300)]] = None
    description: Optional[Text] = None
    stunt_type: Optional[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]] = None
    location: Optional[Annotated[str, StringConstraints(max_length=300)]] = None
    shoot_date: Optional[date] = None
    forecast_wind_kmh: Optional[Wind] = None
    stunt_coordinator_assigned: Optional[bool] = None
    medic_onset: Optional[bool] = None
    crew_signoffs: Optional[int] = Field(None, ge=0, le=500)
    equipment_confirmed: Optional[List[Name]] = None
    characters: Optional[List[Name]] = None
    dialogue_script: Optional[List[dict]] = None
    risk_rating: Optional[Annotated[str, StringConstraints(max_length=50)]] = None


class SceneCreate(SceneFields):
    production_id: str
    script_id: Optional[str] = None
    scene_number: Name


class SceneUpdate(SceneFields):
    scene_number: Optional[Name] = None


class BatchScene(SceneFields):
    # Script intake adds planning notes the scene table has no column for; they are not safety facts.
    model_config = ConfigDict(extra="ignore")
    scene_number: Optional[Name] = None


class SceneBatch(In):
    production_id: str
    script_id: Optional[str] = None
    scenes: List[BatchScene] = Field(min_length=1, max_length=500)


# ─── Actor profiles ──────────────────────────────────────────────────
class ActorProfileOut(Out):
    id: str
    production_id: str
    character_name: str
    actor_name: Str = "Unassigned"
    bio_notes: Str = ""
    assigned_scene_ids: StrList = []
    dialogues_by_scene: AnyDict = {}
    rehearsal_stats: AnyDict = {}
    created_at: Utc


class ActorProfileCreate(In):
    production_id: str
    character_name: Name
    actor_name: Optional[Name] = None
    bio_notes: Optional[Text] = None
    assigned_scene_ids: List[str] = []
    dialogues_by_scene: dict = {}


# ─── Compliance ──────────────────────────────────────────────────────
class ComplianceCheckOut(Out):
    id: str
    scene_id: str
    status: CheckStatus
    violations: StrList
    checked_by_agent: str
    requested_by_user_id: Optional[str] = None
    grafana_pushed: Flag
    overridden_by_user_id: Optional[str]
    override_reason: Optional[str]
    created_at: Utc


class ComplianceHistoryItem(ComplianceCheckOut):
    scene_number: str
    production_id: str
    overridden_by_name: Optional[str] = None
    requested_by_name: Optional[str] = None


class ComplianceCheckCreate(In):
    scene_id: str
    status: CheckStatus
    violations: List[str] = []
    checked_by_agent: str
    requested_by_user_id: Optional[str] = None


class OverrideRequest(In):
    user_id: str
    reason: Reason


# ─── Scripts ─────────────────────────────────────────────────────────
class ScriptOut(Out):
    id: str
    production_id: str
    source_pdf_uri: Optional[str]
    parsed_at: Optional[Utc]
    status: str
    created_at: Utc


class ScriptCreate(In):
    production_id: str
    source_pdf_uri: Optional[str] = None


class ScriptUpdate(In):
    status: Optional[Literal["uploaded", "parsing", "parsed", "failed"]] = None
    source_pdf_uri: Optional[str] = None
    parsed_at: Optional[datetime] = None


# ─── Media ───────────────────────────────────────────────────────────
class MediaAssetOut(Out):
    id: str
    scene_id: str
    type: AssetType
    storage_uri: str
    generated_by_agent: str
    prompt_used: Optional[str]
    approved: Flag
    approved_by_user_id: Optional[str]
    created_at: Utc


class MediaAssetCreate(In):
    scene_id: str
    type: AssetType
    storage_uri: str
    generated_by_agent: str
    prompt_used: Optional[str] = None


class ApproveAssetRequest(In):
    user_id: str


# ─── Rehearsal ───────────────────────────────────────────────────────
class RehearsalSessionOut(Out):
    id: str
    scene_id: str
    actor_id: str
    transcript_uri: Optional[str]
    transcript: Optional[str] = None
    summary: Optional[str]
    started_at: Utc
    ended_at: Optional[Utc]


class RehearsalSessionCreate(In):
    scene_id: str
    actor_id: str


class RehearsalSessionEnd(In):
    transcript: Optional[str] = None
    summary: Optional[str] = None


# ─── Dailies ─────────────────────────────────────────────────────────
class DailiesOut(Out):
    id: str
    scene_id: str
    video_uri: str
    transcript: Optional[Any] = None
    captions_uri: Optional[str] = None
    sentiment_flags: Optional[Any] = None
    caption_metadata: Optional[Any] = None
    safety_hazard_flags: Optional[Any] = None
    vfx_concept_uris: Optional[List[str]] = None
    score_audio_uri: Optional[str] = None
    created_at: Utc


class DailiesCreate(In):
    scene_id: str
    video_uri: str


class DailiesUpdate(In):
    transcript: Optional[Any] = None
    captions_uri: Optional[str] = None
    sentiment_flags: Optional[Any] = None
    caption_metadata: Optional[Any] = None
    safety_hazard_flags: Optional[Any] = None
    vfx_concept_uris: Optional[List[str]] = None
    score_audio_uri: Optional[str] = None


# ─── Productions ─────────────────────────────────────────────────────
class ProductionOut(Out):
    id: str
    name: str
    owner_id: Optional[str]
    created_at: Utc


class ProductionCreate(In):
    name: Name
    owner_id: Optional[str] = None


class ProductionUpdate(In):
    name: Optional[Name] = None
    owner_id: Optional[str] = None


# ─── Users ───────────────────────────────────────────────────────────
class UserOut(Out):
    id: str
    email: str
    display_name: str
    role: Role
    email_verified_at: Optional[Utc] = None
    disabled_at: Optional[Utc] = None
    created_at: Utc


class UserCreate(In):
    email: Email
    display_name: Name
    role: Role = "actor"


class UserUpdate(In):
    email: Optional[Email] = None
    display_name: Optional[Name] = None
    role: Optional[Role] = None
    disabled: Optional[bool] = None


# ─── Box-office estimate ─────────────────────────────────────────────
class BoxOfficePredictionRequest(BaseModel):
    budget: float = Field(50_000_000.0, ge=10_000, le=2_000_000_000, allow_inf_nan=False)
    release_month: int = Field(6, ge=1, le=12)
    genres: List[str] = ["Action", "Adventure"]
    runtime: int = Field(110, ge=30, le=300)
    is_franchise: bool = False
    has_homepage: bool = True
    stunt_count: int = Field(2, ge=0, le=1000)
    has_high_impact_stunt: bool = True
    director_tier: Literal["top_tier", "mid_tier", "indie", "debut"] = "mid_tier"
    lead_cast_tier: Literal["superstar", "established", "rising", "unknown"] = "established"
    production_company_tier: Literal["major_studio", "mid_major", "indie"] = "major_studio"
    script_overview: Text = ""
