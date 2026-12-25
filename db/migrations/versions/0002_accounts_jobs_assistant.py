"""Sign-in, audit events, saved jobs, the assistant, archiving and foreign-key indexes.

Revision ID: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NEW_COLUMNS = {
    "users": [("password_hash", sa.String), ("google_sub", sa.String),
              ("email_verified_at", sa.DateTime(timezone=True)), ("disabled_at", sa.DateTime(timezone=True))],
    "productions": [("archived_at", sa.DateTime(timezone=True))],
    "scenes": [("safety_changed_at", sa.DateTime(timezone=True)), ("archived_at", sa.DateTime(timezone=True))],
    "safety_rules": [("updated_at", sa.DateTime(timezone=True))],
    "compliance_checks": [("requested_by_user_id", sa.String(36))],
    "rehearsal_sessions": [("transcript", sa.Text)],
}
INDEXES = [
    ("scripts", "production_id"), ("scenes", "production_id"), ("actor_profiles", "production_id"),
    ("compliance_checks", "scene_id"), ("media_assets", "scene_id"), ("rehearsal_sessions", "scene_id"),
    ("rehearsal_sessions", "actor_id"), ("dailies", "scene_id"),
]


def _when(name, nullable=True):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _ref(name, target, nullable=False, index=True):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=nullable, index=index)


def _created():
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now())


def _drop_stunt_type_foreign_key():
    """Old databases only: a scene may hold a type with no rule yet, and the safety check blocks it."""
    for key in sa.inspect(op.get_bind()).get_foreign_keys("scenes"):
        if key["constrained_columns"] == ["stunt_type"]:
            name = key["name"] or "fk_scenes_stunt_type_safety_rules"
            naming = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
            with op.batch_alter_table("scenes", naming_convention=naming) as batch:
                batch.drop_constraint(name, type_="foreignkey")


def upgrade():
    _drop_stunt_type_foreign_key()
    for table, columns in NEW_COLUMNS.items():
        for name, kind in columns:
            op.add_column(table, sa.Column(name, kind))
    for table, column in INDEXES:
        op.create_index(f"ix_{table}_{column}", table, [column])

    op.create_table("auth_sessions", sa.Column("id", sa.String(64), primary_key=True), _ref("user_id", "users.id"),
                    _when("expires_at", False), _when("last_seen_at", False), _created())
    op.create_table("auth_tokens", sa.Column("id", sa.String(64), primary_key=True), _ref("user_id", "users.id"),
                    sa.Column("emailed", sa.Boolean, nullable=False), _when("expires_at", False), _created())
    op.create_table("audit_events", sa.Column("id", sa.String(36), primary_key=True),
                    _ref("user_id", "users.id", nullable=True, index=False),
                    sa.Column("action", sa.String, nullable=False), sa.Column("target_id", sa.String),
                    sa.Column("detail", sa.JSON), sa.Column("created_at", sa.DateTime(timezone=True), index=True))
    op.create_table("jobs", sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("type", sa.String, nullable=False), _ref("owner_id", "users.id"),
                    sa.Column("status", sa.String, nullable=False), sa.Column("params", sa.JSON),
                    sa.Column("result", sa.JSON), sa.Column("error", sa.Text), _created(), _when("completed_at"))
    op.create_table("chat_threads", sa.Column("id", sa.String(36), primary_key=True), _ref("user_id", "users.id"),
                    _ref("production_id", "productions.id", nullable=True, index=False),
                    sa.Column("title", sa.String, nullable=False), _created())
    op.create_table("chat_messages", sa.Column("id", sa.String(36), primary_key=True),
                    _ref("thread_id", "chat_threads.id"), sa.Column("role", sa.String, nullable=False),
                    sa.Column("content", sa.Text, nullable=False), _created())
    op.create_table("chat_actions", sa.Column("id", sa.String(36), primary_key=True),
                    _ref("thread_id", "chat_threads.id"), _ref("user_id", "users.id", index=False),
                    sa.Column("kind", sa.String, nullable=False), sa.Column("params", sa.JSON, nullable=False),
                    sa.Column("summary", sa.Text, nullable=False), sa.Column("status", sa.String, nullable=False),
                    sa.Column("result", sa.JSON), _created())


def downgrade():
    for table in ("chat_actions", "chat_messages", "chat_threads", "jobs", "audit_events", "auth_tokens",
                  "auth_sessions"):
        op.drop_table(table)
    for table, column in INDEXES:
        op.drop_index(f"ix_{table}_{column}", table_name=table)
    for table, columns in NEW_COLUMNS.items():
        for name, _ in columns:
            op.drop_column(table, name)
