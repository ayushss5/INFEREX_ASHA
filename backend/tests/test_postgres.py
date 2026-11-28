"""The visits API suite against a real PostgreSQL. Skipped unless TEST_DATABASE_URL is set.

scripts/test-postgres.sh starts a throwaway postgres:16-alpine container and runs this file. Everything here happens
in uniquely named schemas that are dropped afterwards, so the public schema of TEST_DATABASE_URL is never touched.
Sessions run with TimeZone=Asia/Kolkata to prove timestamps are handled as UTC instants, not server-local time.
"""

import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, make_url, select, text
from sqlalchemy.orm import Session

from app.api.visits import store_visit
from app.config import Settings
from app.db import normalize_url
from app.main import create_app
from app.orm import Base, VisitEntryRow, VisitRow
from tests.api.conftest import confirmed, reconfirm  # noqa: F401  (fixtures)
from tests.api.test_visits import (  # noqa: F401  (collected again here, against PostgreSQL)
    test_concurrent_conflicting_save_is_409,
    test_concurrent_identical_save_is_idempotent,
    test_confirmed_at_round_trips_as_utc,
    test_conflicting_save_leaves_entries_untouched,
    test_create_visit,
    test_csv_bom_header_and_hindi,
    test_deleting_a_visit_removes_its_entries,
    test_different_payload_same_id_conflicts,
    test_duplicate_entry_ids_rejected,
    test_entries_flag_missing_information,
    test_entries_written_with_visit,
    test_filters,
    test_id_mismatch_rejected,
    test_identical_put_is_idempotent,
    test_incentives_endpoint,
    test_storage_failure_on_read_is_503,
    test_storage_failure_on_write_is_503,
    test_unconfirmed_rejected,
    test_unknown_worker_rejected,
    test_worker_removed_mid_save_is_422,
)

PG_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not PG_URL, reason="TEST_DATABASE_URL is not set; run scripts/test-postgres.sh to test against PostgreSQL in Docker")

MIGRATIONS = sorted((Path(__file__).resolve().parents[2] / "supabase" / "migrations").glob("*.sql"))
TABLES = ("workers", "visits", "visit_entries")


def _libpq(url: str) -> str:
    """psycopg wants a plain libpq URL, without SQLAlchemy's +driver suffix."""
    return make_url(normalize_url(url)).set(drivername="postgresql").render_as_string(hide_password=False)


def _in_schema(schema: str) -> str:
    url = make_url(normalize_url(PG_URL))
    return url.update_query_dict({"options": f"-csearch_path={schema} -cTimeZone=Asia/Kolkata"}).render_as_string(
        hide_password=False)


@pytest.fixture(scope="module")
def admin():
    engine = create_engine(normalize_url(PG_URL), isolation_level="AUTOCOMMIT")
    yield engine
    engine.dispose()


def _new_schema(admin, migrate: bool) -> str:
    import psycopg

    name = f"bolo_test_{uuid.uuid4().hex[:10]}"
    with admin.connect() as c:
        c.exec_driver_sql(f"CREATE SCHEMA {name}")
    if migrate:
        with psycopg.connect(_libpq(PG_URL)) as conn:  # one transaction, like `psql -1`
            conn.execute(f"SET LOCAL search_path TO {name}")
            for migration in MIGRATIONS:
                conn.execute(migration.read_text())
    return name


@pytest.fixture(scope="module")
def schemas(admin):
    made: list[str] = []

    def make(migrate: bool = True) -> str:
        made.append(_new_schema(admin, migrate))
        return made[-1]

    yield make
    with admin.connect() as c:
        for name in made:
            c.exec_driver_sql(f"DROP SCHEMA {name} CASCADE")


@pytest.fixture(scope="module")
def migrated(schemas):
    """The visits suite runs on tables created by the Supabase migration, not by the ORM."""
    return schemas(migrate=True)


@pytest.fixture
def settings(migrated, admin, tmp_path):
    with admin.connect() as c:
        c.exec_driver_sql(f"TRUNCATE {', '.join(f'{migrated}.{t}' for t in TABLES)}")
    return Settings(database_url=_in_schema(migrated), static_dir=str(tmp_path / "nostatic"), demo_seed=False)


def _dispose(client: TestClient) -> None:
    client.app.state.sessions.kw["bind"].dispose()


@pytest.fixture
def client(settings):
    c = TestClient(create_app(settings))
    yield c
    _dispose(c)


def test_capabilities_report_postgres(client):
    assert client.get("/api/capabilities").json()["storage"] == {
        "backend": "postgres", "provider": "postgres", "fallback": False, "detail": None}


def test_seed_workers_and_synthetic_visits_on_postgres(settings):
    seeded = settings.model_copy(update={"demo_seed": True})
    c = TestClient(create_app(seeded))
    workers = c.get("/api/workers").json()
    assert [w["display_name"] for w in workers] == ["Sunita (Demo)", "Rekha (Demo)", "Mitali (Demo)"]
    visits = c.get("/api/visits").json()
    assert len(visits) >= 10
    assert all(v["visit"]["is_synthetic"] for v in visits)
    assert sum(not v["is_complete"] for v in visits) == 3
    with c.app.state.sessions() as s:
        assert s.scalar(select(func.count()).select_from(VisitEntryRow)) == sum(len(v["visit"]["entries"]) for v in visits)
    _dispose(c)
    again = TestClient(create_app(seeded))  # a restart must not seed twice
    assert len(again.get("/api/visits").json()) == len(visits)
    _dispose(again)


def test_concurrent_identical_saves_store_one_visit(client, confirmed, monkeypatch):  # noqa: F811
    # Real concurrency: every thread passes the existence check before any of them inserts.
    v, n = confirmed(), 4
    barrier, local, real_get = threading.Barrier(n), threading.local(), Session.get

    def get(self, entity, ident, **kw):
        found = real_get(self, entity, ident, **kw)
        if entity is VisitRow and not getattr(local, "waited", False):
            local.waited = True
            barrier.wait(timeout=20)
        return found

    monkeypatch.setattr(Session, "get", get)
    results, errors = [], []

    def save():
        try:
            with client.app.state.sessions() as s:
                results.append(store_visit(s, v, datetime.now(timezone.utc)))
        except Exception as exc:  # noqa: BLE001 - any exception is the failure being tested for
            errors.append(exc)

    threads = [threading.Thread(target=save) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == []
    assert sorted(results) == [False] * (n - 1) + [True]
    assert len(client.get("/api/visits").json()) == 1


def test_columns_are_native_postgres_types(client, confirmed, migrated, admin):  # noqa: F811
    v = confirmed()
    client.put(f"/api/visits/{v.id}", content=v.model_dump_json(), headers={"content-type": "application/json"})
    with admin.connect() as c:
        kinds = c.execute(text(f"SELECT pg_typeof(confirmed_at)::text, pg_typeof(payload)::text, "
                               f"payload -> 'village' ->> 'value' FROM {migrated}.visits")).one()
    assert tuple(kinds) == ("timestamp with time zone", "jsonb", "रामपुर")


def _shape(conn, schema: str):
    prefix = {"s": schema, "p": f"{schema}."}
    columns = conn.execute(text(
        "SELECT table_name, ordinal_position, column_name, data_type, is_nullable, column_default "
        "FROM information_schema.columns WHERE table_schema = :s ORDER BY 1, 2"), prefix).all()
    constraints = conn.execute(text(
        "SELECT rel.relname, con.conname, con.contype, replace(pg_get_constraintdef(con.oid), :p, '') "
        "FROM pg_constraint con JOIN pg_class rel ON rel.oid = con.conrelid "
        "JOIN pg_namespace n ON n.oid = rel.relnamespace WHERE n.nspname = :s ORDER BY 1, 2"), prefix).all()
    indexes = conn.execute(text(
        "SELECT tablename, indexname, replace(indexdef, :p, '') FROM pg_indexes WHERE schemaname = :s ORDER BY 1, 2"),
        prefix).all()
    return columns, constraints, indexes


def test_migration_matches_the_models_exactly(schemas, migrated, admin):
    from_models = schemas(migrate=False)
    engine = create_engine(_in_schema(from_models))
    Base.metadata.create_all(engine)
    engine.dispose()
    with admin.connect() as c:
        mig_cols, mig_cons, mig_idx = _shape(c, migrated)
        orm_cols, orm_cons, orm_idx = _shape(c, from_models)
    assert {r[0] for r in mig_cols} == set(TABLES)
    assert mig_cols == orm_cols
    assert mig_cons == orm_cons
    assert mig_idx == orm_idx


def _rls(conn, schema: str) -> dict[str, bool]:
    rows = conn.execute(text(
        "SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = :s AND c.relkind = 'r'"), {"s": schema}).all()
    return dict(rows)


def _policies(conn, schema: str) -> int:
    return conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname = :s"), {"s": schema}).scalar()


def _role_exists(conn, role: str) -> bool:
    return conn.execute(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :r)"), {"r": role}).scalar()


def test_migration_enables_rls_without_policies(migrated, admin):
    with admin.connect() as c:
        assert _rls(c, migrated) == {t: True for t in TABLES}
        assert _policies(c, migrated) == 0


def test_tables_the_app_creates_itself_are_locked_down(schemas, admin, tmp_path):
    # No migration applied: the app creates the tables on startup and must secure them like the migration does.
    fresh = schemas(migrate=False)
    with admin.connect() as c:
        supabase_roles = [r for r in ("anon", "authenticated") if _role_exists(c, r)]
        for role in supabase_roles:  # what Supabase's default privileges do for new tables in an exposed schema
            c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {fresh} TO {role}")
            c.exec_driver_sql(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {fresh} GRANT ALL ON TABLES TO {role}")
    c = TestClient(create_app(Settings(database_url=_in_schema(fresh), static_dir=str(tmp_path), demo_seed=False)))
    assert c.get("/api/capabilities").json()["storage"]["detail"] is None
    _dispose(c)
    with admin.connect() as conn:
        assert _rls(conn, fresh) == {t: True for t in TABLES}
        assert _policies(conn, fresh) == 0
        for role in supabase_roles:
            for table in TABLES:
                granted = conn.execute(text("SELECT has_table_privilege(:r, :t, 'SELECT,INSERT,UPDATE,DELETE')"),
                                       {"r": role, "t": f"{fresh}.{table}"}).scalar()
                assert granted is False, f"{role} can still reach {table}"
