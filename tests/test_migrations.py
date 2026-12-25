"""An existing database must survive the upgrade with its data."""

import os
import sqlite3
import subprocess
import sys

from tests.conftest import _scratch

OLD = """
CREATE TABLE users (id VARCHAR PRIMARY KEY, email VARCHAR NOT NULL, role VARCHAR, display_name VARCHAR, created_at DATETIME);
CREATE TABLE safety_rules (stunt_type VARCHAR PRIMARY KEY, requires_stunt_coordinator BOOLEAN,
    requires_medic_onset BOOLEAN, max_wind_speed_kmh FLOAT, min_crew_signoffs INTEGER, required_equipment JSON);
CREATE TABLE productions (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, owner_id VARCHAR, created_at DATETIME);
CREATE TABLE scenes (id VARCHAR PRIMARY KEY, production_id VARCHAR NOT NULL, script_id VARCHAR,
    scene_number VARCHAR NOT NULL, header VARCHAR, description TEXT, stunt_type VARCHAR REFERENCES safety_rules(stunt_type),
    location VARCHAR, shoot_date DATE, forecast_wind_kmh FLOAT, stunt_coordinator_assigned BOOLEAN, medic_onset BOOLEAN,
    crew_signoffs INTEGER, equipment_confirmed JSON, characters JSON, dialogue_script JSON, risk_rating VARCHAR,
    created_at DATETIME);
INSERT INTO users VALUES ('u1', 'old@example.com', 'admin', 'Old Admin', '2026-01-01 00:00:00');
INSERT INTO productions VALUES ('p1', 'Old film', 'u1', '2026-01-01 00:00:00');
INSERT INTO scenes (id, production_id, scene_number, stunt_type, created_at)
    VALUES ('s1', 'p1', 'SC-1', 'High-Speed Vehicle Chase', '2026-01-01 00:00:00');
"""


def test_old_database_is_upgraded_in_place():
    path = _scratch / "old.db"
    with sqlite3.connect(path) as db:
        db.executescript(OLD)
    code = "import asyncio; from mcp_server.database import init_db; asyncio.run(init_db())"
    environment = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{path.as_posix()}"}
    for _ in range(2):  # the second start must change nothing
        subprocess.run([sys.executable, "-c", code], env=environment, check=True)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT stunt_type, archived_at FROM scenes").fetchall() == [("High-Speed Vehicle Chase", None)]
        assert db.execute("SELECT email, password_hash FROM users").fetchall() == [("old@example.com", None)]
        assert db.execute("SELECT count(*) FROM safety_rules").fetchone()[0] == 6
        assert db.execute("SELECT count(*) FROM auth_sessions").fetchone()[0] == 0
