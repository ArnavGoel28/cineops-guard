"""Baseline: the schema as it stood before migrations existed.

Adopts databases created by the old create_all startup: tables that exist are kept, and columns the
old ad-hoc ALTER TABLE statements may have missed are added.

Revision ID: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.String(36), primary_key=True)


def _ref(name, target, nullable=True):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=nullable)


def _when(name="created_at", default=True):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now() if default else None)


def _tables():
    return {
        "users": [
            _id(),
            sa.Column("email", sa.String, unique=True, nullable=False),
            sa.Column("display_name", sa.String, nullable=False),
            sa.Column("role", sa.Enum("safety_lead", "ad", "director", "actor", "sound", "admin",
                                      name="user_role"), nullable=False),
            _when(),
        ],
        "productions": [_id(), sa.Column("name", sa.String, nullable=False), _ref("owner_id", "users.id"), _when()],
        "scripts": [
            _id(), _ref("production_id", "productions.id", False),
            sa.Column("source_pdf_uri", sa.String), _when("parsed_at", False),
            sa.Column("status", sa.Enum("uploaded", "parsing", "parsed", "failed", name="script_status"),
                      nullable=False),
            _when(),
        ],
        "safety_rules": [
            sa.Column("stunt_type", sa.String, primary_key=True),
            sa.Column("requires_stunt_coordinator", sa.Boolean, nullable=False),
            sa.Column("requires_medic_onset", sa.Boolean, nullable=False),
            sa.Column("max_wind_speed_kmh", sa.Float, nullable=False),
            sa.Column("min_crew_signoffs", sa.Integer, nullable=False),
            sa.Column("required_equipment", sa.JSON, nullable=False),
        ],
        "scenes": [
            _id(), _ref("production_id", "productions.id", False), _ref("script_id", "scripts.id"),
            sa.Column("scene_number", sa.String, nullable=False), sa.Column("header", sa.String),
            sa.Column("description", sa.Text), sa.Column("stunt_type", sa.String), sa.Column("location", sa.String),
            sa.Column("shoot_date", sa.Date), sa.Column("forecast_wind_kmh", sa.Float),
            sa.Column("stunt_coordinator_assigned", sa.Boolean), sa.Column("medic_onset", sa.Boolean),
            sa.Column("crew_signoffs", sa.Integer), sa.Column("equipment_confirmed", sa.JSON),
            sa.Column("characters", sa.JSON), sa.Column("dialogue_script", sa.JSON),
            sa.Column("risk_rating", sa.String), _when(),
        ],
        "safety_budgets": [
            _id(), _ref("scene_id", "scenes.id", False), sa.Column("category", sa.String, nullable=False),
            sa.Column("allocated_amount", sa.Float, nullable=False), sa.Column("spent_amount", sa.Float), _when(),
        ],
        "actor_profiles": [
            _id(), _ref("production_id", "productions.id", False),
            sa.Column("character_name", sa.String, nullable=False), sa.Column("actor_name", sa.String),
            sa.Column("bio_notes", sa.Text), sa.Column("assigned_scene_ids", sa.JSON),
            sa.Column("dialogues_by_scene", sa.JSON), sa.Column("rehearsal_stats", sa.JSON), _when(),
        ],
        "compliance_checks": [
            _id(), _ref("scene_id", "scenes.id", False),
            sa.Column("status", sa.Enum("approved", "blocked", name="compliance_status"), nullable=False),
            sa.Column("violations", sa.JSON), sa.Column("checked_by_agent", sa.String, nullable=False),
            sa.Column("grafana_pushed", sa.Boolean), _ref("overridden_by_user_id", "users.id"),
            sa.Column("override_reason", sa.Text), _when(),
        ],
        "media_assets": [
            _id(), _ref("scene_id", "scenes.id", False),
            sa.Column("type", sa.Enum("storyboard_panel", "mood_music", "dialogue_read", name="asset_type"),
                      nullable=False),
            sa.Column("storage_uri", sa.String, nullable=False),
            sa.Column("generated_by_agent", sa.String, nullable=False), sa.Column("prompt_used", sa.Text),
            sa.Column("approved", sa.Boolean), _ref("approved_by_user_id", "users.id"), _when(),
        ],
        "rehearsal_sessions": [
            _id(), _ref("scene_id", "scenes.id", False), _ref("actor_id", "users.id", False),
            sa.Column("transcript_uri", sa.String), sa.Column("summary", sa.Text),
            _when("started_at"), _when("ended_at", False),
        ],
        "dailies": [
            _id(), _ref("scene_id", "scenes.id", False), sa.Column("video_uri", sa.String, nullable=False),
            sa.Column("transcript", sa.JSON), sa.Column("captions_uri", sa.String),
            sa.Column("sentiment_flags", sa.JSON), sa.Column("caption_metadata", sa.JSON),
            sa.Column("safety_hazard_flags", sa.JSON), sa.Column("vfx_concept_uris", sa.JSON),
            sa.Column("score_audio_uri", sa.String), _when(),
        ],
    }


def upgrade():
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())
    for name, columns in _tables().items():
        if name not in existing:
            op.create_table(name, *columns)
            continue
        present = {column["name"] for column in inspector.get_columns(name)}
        for column in columns:
            if column.name not in present:
                op.add_column(name, column)


def downgrade():
    raise NotImplementedError("The baseline cannot be downgraded; restore a backup instead.")
