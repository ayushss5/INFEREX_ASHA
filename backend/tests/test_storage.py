"""Database URL handling, storage status, the no-secret SQLite fallback and SQLite schema upgrades."""

import json
import socket
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app import db
from app.api.visits import _hash
from app.config import Settings
from app.db import SECURITY_STATEMENTS, fallback_url, normalize_url, open_storage, storage_provider
from app.engine.rules import extract_rules
from app.main import create_app
from app.orm import VisitEntryRow
from tests.api.test_visits import put

MIGRATIONS = sorted((Path(__file__).resolve().parents[2] / "supabase" / "migrations").glob("*.sql"))


@pytest.mark.parametrize("given, expected", [
    ("sqlite://", "sqlite://"),
    ("sqlite:////data/bolo.db", "sqlite:////data/bolo.db"),
    ("postgres://bolo:pw@db.internal:5432/bolo", "postgresql+psycopg://bolo:pw@db.internal:5432/bolo"),
    ("postgresql://bolo:pw@localhost/bolo", "postgresql+psycopg://bolo:pw@localhost/bolo"),
    ("postgresql+psycopg2://bolo:pw@localhost/bolo", "postgresql+psycopg://bolo:pw@localhost/bolo"),
    ("postgresql://postgres:p%40ss@db.abcdefgh.supabase.co:5432/postgres",
     "postgresql+psycopg://postgres:p%40ss@db.abcdefgh.supabase.co:5432/postgres?sslmode=require"),
    ("postgres://postgres.abcdefgh:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
     "postgresql+psycopg://postgres.abcdefgh:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"),
    ("postgresql://postgres:pw@db.abcdefgh.supabase.co:5432/postgres?sslmode=verify-full",
     "postgresql+psycopg://postgres:pw@db.abcdefgh.supabase.co:5432/postgres?sslmode=verify-full"),
    # Prisma-style strings copied from the Supabase dashboard carry an option libpq rejects
    ("postgresql://postgres.abcdefgh:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?pgbouncer=true",
     "postgresql+psycopg://postgres.abcdefgh:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"),
])
def test_normalize_url(given, expected):
    assert normalize_url(given) == expected


@pytest.mark.parametrize("url, provider", [
    ("sqlite:////data/bolo.db", "sqlite"),
    ("postgresql://u:p@localhost/bolo", "postgres"),
    ("postgres://u:p@db.abcdefgh.supabase.co/postgres", "supabase"),
    ("postgresql://u:p@aws-0-eu-west-1.pooler.supabase.com/postgres", "supabase"),
])
def test_storage_provider(url, provider):
    assert storage_provider(url) == provider


def _closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _client(tmp_path, url, **kw) -> TestClient:
    return TestClient(create_app(Settings(database_url=url, static_dir=str(tmp_path / "nostatic"), **kw)))


def test_capabilities_report_sqlite_by_default(tmp_path):
    caps = _client(tmp_path, "sqlite://", demo_seed=False).get("/api/capabilities").json()
    assert caps["storage"] == {"backend": "sqlite", "provider": "sqlite", "fallback": False, "detail": None}


def test_unreachable_postgres_falls_back_to_local_sqlite(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "FALLBACK_DIRS", (tmp_path / "data",))
    (tmp_path / "data").mkdir()
    c = _client(tmp_path, f"postgresql://bolo:secretpw@127.0.0.1:{_closed_port()}/bolo", demo_seed=True)
    assert c.get("/api/health").json() == {"ok": True, "database": "ok"}   # the fallback database answers
    storage = c.get("/api/capabilities").json()["storage"]
    assert storage["backend"] == "sqlite" and storage["provider"] == "sqlite" and storage["fallback"] is True
    assert "PostgreSQL" in storage["detail"] and "SQLite" in storage["detail"]
    assert "secretpw" not in json.dumps(storage)
    assert (tmp_path / "data" / "bolo-fallback.db").is_file()
    assert len(c.get("/api/visits").json()) >= 10  # seeding works on the fallback too


def test_unreachable_supabase_is_never_reported_as_supabase(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "FALLBACK_DIRS", (tmp_path / "data",))
    # hostaddr skips DNS, so this fails fast and offline while the host still reads as Supabase
    url = f"postgresql://postgres:secretpw@db.abcdefgh.supabase.co:{_closed_port()}/postgres?hostaddr=127.0.0.1"
    storage = _client(tmp_path, url, demo_seed=False).get("/api/capabilities").json()["storage"]
    assert storage["provider"] == "sqlite" and storage["backend"] == "sqlite" and storage["fallback"] is True
    assert "Supabase" in storage["detail"]
    assert "secretpw" not in json.dumps(storage)


def test_fallback_location(tmp_path):
    data, tmp = tmp_path / "data", tmp_path / "tmp" / "bolo-asha"
    assert fallback_url((data, tmp)) == f"sqlite:///{tmp / 'bolo-fallback.db'}"  # /data absent: temp dir, created
    assert tmp.is_dir()
    data.mkdir()
    assert fallback_url((data, tmp)) == f"sqlite:///{data / 'bolo-fallback.db'}"


def test_saves_work_on_the_fallback(tmp_path, monkeypatch, hi):
    monkeypatch.setattr(db, "FALLBACK_DIRS", (tmp_path / "data",))
    c = _client(tmp_path, f"postgresql://bolo:pw@127.0.0.1:{_closed_port()}/bolo", demo_seed=False)
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id="demo-asha-1")
    v.entries[0].age_years.value, v.entries[0].age_years.source = 7, "picker"
    v = c.app.state.confirmations.confirm(v, datetime.now(timezone.utc))
    assert put(c, v).json()["created"] is True


def test_demo_roster_exists_without_synthetic_visits(tmp_path):
    # The ASHA app signs in as these workers, so saves work with DEMO_SEED=false too.
    c = _client(tmp_path, "sqlite://", demo_seed=False)
    assert [w["id"] for w in c.get("/api/workers").json()] == ["demo-asha-1", "demo-asha-2", "demo-asha-3"]
    assert c.get("/api/visits").json() == []


def test_seeding_is_idempotent_across_restarts(tmp_path):
    url = f"sqlite:///{tmp_path / 'bolo.db'}"
    first = len(_client(tmp_path, url, demo_seed=True).get("/api/visits").json())
    again = _client(tmp_path, url, demo_seed=True)
    assert len(again.get("/api/visits").json()) == first
    assert len(again.get("/api/workers").json()) == 3


LEGACY_SCHEMA = """
CREATE TABLE workers (id VARCHAR NOT NULL, display_name VARCHAR NOT NULL, village VARCHAR NOT NULL,
    language VARCHAR NOT NULL, PRIMARY KEY (id));
CREATE TABLE visits (id VARCHAR NOT NULL, worker_id VARCHAR NOT NULL, language VARCHAR NOT NULL,
    confirmed_at DATETIME NOT NULL, is_synthetic BOOLEAN NOT NULL, is_complete BOOLEAN NOT NULL, payload JSON NOT NULL,
    payload_hash VARCHAR NOT NULL, created_at DATETIME NOT NULL, PRIMARY KEY (id));
"""


def test_legacy_sqlite_file_is_upgraded(tmp_path, hi):
    # A /data/bolo.db written by the previous release (no workers.created_at, no visit_entries) must keep working.
    path = tmp_path / "bolo.db"
    v = extract_rules(hi.scenario.step("visit_main").transcript, hi, worker_id="demo-asha-1")
    con = sqlite3.connect(path)
    con.executescript(LEGACY_SCHEMA)
    con.execute("INSERT INTO workers VALUES ('demo-asha-1', 'Sunita (Demo)', 'रामपुर', 'hi')")
    con.execute("INSERT INTO visits VALUES (?, 'demo-asha-1', 'hi', '2026-11-20 09:30:00.000000', 1, 0, ?, ?, "
                "'2026-11-20 09:31:00.000000')", (v.id, v.model_dump_json(), _hash(v)))
    con.commit()
    con.close()

    c = _client(tmp_path, f"sqlite:///{path}", demo_seed=True)
    assert len(c.get("/api/workers").json()) == 3
    assert [x["visit"]["id"] for x in c.get("/api/visits").json()] == [v.id]  # not re-seeded: data already there
    sessions = c.app.state.sessions
    with sessions() as s:
        rows = s.scalars(select(VisitEntryRow).where(VisitEntryRow.visit_id == v.id)).all()
    assert [r.entry_id for r in sorted(rows, key=lambda r: r.position)] == [e.id for e in v.entries]
    cols = {col["name"] for col in inspect(sessions.kw["bind"]).get_columns("workers")}
    assert "created_at" in cols


def test_sqlite_enforces_foreign_keys(tmp_path):
    sessions, _ = open_storage(f"sqlite:///{tmp_path / 'fk.db'}")
    with sessions() as s:
        assert s.connection().exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_migration_carries_the_security_statements():
    # The app applies the same statements when it creates the tables itself, so the two must not drift apart.
    assert MIGRATIONS, "supabase/migrations/*.sql is missing"
    sql = " ".join(" ".join(m.read_text().split()) for m in MIGRATIONS)
    for statement in SECURITY_STATEMENTS:
        assert " ".join(statement.split()) in sql
    assert "create policy" not in sql.lower()
