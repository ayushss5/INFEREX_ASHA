"""Opens the database named by DATABASE_URL: SQLite by default, or Supabase/PostgreSQL.

The app has to start without secrets or network, so a PostgreSQL database that cannot be reached (or prepared) at
startup is replaced by a local SQLite file, and /api/capabilities says so. The browser never talks to the database.
"""

import logging
import os
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, make_url, select
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.orm import Base, VisitRow, entry_rows
from app.schemas import Visit

log = logging.getLogger("bolo.db")

TABLES = ("workers", "visits", "visit_entries")
SUPABASE_HOSTS = ("supabase.co", "supabase.com")
CONNECT_TIMEOUT_S = 10
# /data is the container's volume; elsewhere (local dev, read-only disks) use the temp dir.
FALLBACK_DIRS = (Path("/data"), Path(tempfile.gettempdir()) / "bolo-asha")

# Also in supabase/migrations/20261127000000_init.sql. Row Level Security with no policies denies everything to
# Supabase's PostgREST roles; the app's own connection owns the tables and so is not subject to it.
SECURITY_STATEMENTS = (
    *(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;" for t in TABLES),
    """DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    REVOKE ALL ON TABLE workers, visits, visit_entries FROM anon;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    REVOKE ALL ON TABLE workers, visits, visit_entries FROM authenticated;
  END IF;
END
$$;""",
)

Prepare = Callable[[sessionmaker], None]


@dataclass(frozen=True)
class StorageStatus:
    backend: str  # "postgres" | "sqlite": what is actually storing visits right now
    provider: str  # "supabase" | "postgres" | "sqlite"
    fallback: bool = False
    detail: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def _url(url: str | URL) -> URL:
    url = make_url(url)
    if url.get_backend_name() in ("postgres", "postgresql"):
        query = {k: v for k, v in url.query.items() if k != "pgbouncer"}  # Prisma-only flag; libpq rejects it
        if (url.host or "").endswith(SUPABASE_HOSTS) and "sslmode" not in query:
            query["sslmode"] = "require"  # Supabase only accepts TLS
        url = url.set(drivername="postgresql+psycopg", query=query)
    return url


def normalize_url(url: str) -> str:
    """postgres:// and postgresql:// (as Supabase hands them out) use the psycopg 3 driver; SQLite is unchanged."""
    return _url(url).render_as_string(hide_password=False)


def storage_provider(url: str) -> str:
    u = _url(url)
    if u.get_backend_name() == "sqlite":
        return "sqlite"
    return "supabase" if "supabase" in (u.host or "") else "postgres"


def on_persistent_mount(path: Path) -> bool:
    """True if the folder is on a mounted filesystem other than the container's root (a Render disk at /data, a Docker
    volume): the only places a SQLite file survives a redeploy."""
    for folder in [Path(path).resolve(), *Path(path).resolve().parents]:
        if folder != Path("/") and os.path.ismount(folder):
            return True
    return False


def fallback_url(candidates: tuple[Path, ...] | None = None) -> str:
    """The first existing, writable directory; the last candidate is created if needed."""
    candidates = candidates or FALLBACK_DIRS
    for directory in candidates[:-1]:
        if directory.is_dir() and os.access(directory, os.W_OK):
            return f"sqlite:///{directory / 'bolo-fallback.db'}"
    candidates[-1].mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{candidates[-1] / 'bolo-fallback.db'}"


def _sessions(engine: Engine) -> sessionmaker:
    return sessionmaker(bind=engine, expire_on_commit=False)


def _enable_foreign_keys(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _sqlite_engine(url: URL) -> Engine:
    kwargs: dict = {"connect_args": {"check_same_thread": False}, "hide_parameters": True}
    if url.database in (None, "", ":memory:"):
        kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    event.listen(engine, "connect", _enable_foreign_keys)
    return engine


def _upgrade_legacy_sqlite(engine: Engine) -> bool:
    """Files written before workers.created_at and visit_entries existed. Returns True if it changed anything."""
    tables = inspect(engine).get_table_names()
    if "workers" not in tables or "created_at" in {c["name"] for c in inspect(engine).get_columns("workers")}:
        return False
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE workers ADD COLUMN created_at DATETIME")
    return True


def _backfill_entries(sessions: sessionmaker) -> None:
    with sessions() as session:
        for row in session.scalars(select(VisitRow).where(~VisitRow.entries.any())).all():
            row.entries = entry_rows(Visit(**row.payload))
        session.commit()


def _open_sqlite(url: URL, prepare: Prepare | None) -> sessionmaker:
    engine = _sqlite_engine(url)
    legacy = _upgrade_legacy_sqlite(engine)
    Base.metadata.create_all(engine)
    sessions = _sessions(engine)
    if legacy:
        _backfill_entries(sessions)
    if prepare:
        prepare(sessions)
    return sessions


def _postgres_engine(url: URL) -> Engine:
    return create_engine(
        url, pool_pre_ping=True, hide_parameters=True,
        # prepare_threshold=None: Supabase's transaction pooler (port 6543) cannot hold prepared statements
        connect_args={"connect_timeout": CONNECT_TIMEOUT_S, "prepare_threshold": None, "application_name": "bolo-asha"},
    )


def _secure_postgres(engine: Engine) -> str | None:
    """Enable RLS / revoke PostgREST roles if the migration did not. Returns a warning if that is not possible."""
    check = "SELECT bool_and(relrowsecurity) FROM pg_class WHERE oid IN (" + ", ".join(
        f"to_regclass('{t}')" for t in TABLES) + ")"
    with engine.connect() as conn:
        if conn.exec_driver_sql(check).scalar():
            return None
    try:
        with engine.begin() as conn:
            for statement in SECURITY_STATEMENTS:
                conn.exec_driver_sql(statement)
    except SQLAlchemyError as exc:
        log.warning("could not enable row level security: %s", _reason(exc))
        return "row level security is not enabled; apply supabase/migrations/20261127000000_init.sql"
    return None


def _reason(exc: BaseException) -> str:
    orig = getattr(exc, "orig", None) or exc
    first = (str(orig).strip().splitlines() or [""])[0]
    return f"{type(orig).__name__}: {first}"[:300]


def open_storage(database_url: str, prepare: Prepare | None = None, *,
                 require_persistent: bool = False) -> tuple[sessionmaker, StorageStatus]:
    """Create missing tables, run `prepare` (seeding), and say what is actually being used. With require_persistent
    (production), refuse storage that would lose visits instead of falling back to it."""
    url = _url(database_url)
    if url.get_backend_name() == "sqlite":
        if require_persistent:
            if url.database in (None, "", ":memory:"):
                raise RuntimeError("DATABASE_URL is an in-memory SQLite database, which is not persistent: set "
                                   "sqlite:////data/bolo.db on a persistent disk, or a PostgreSQL URL")
            folder = Path(url.database).resolve().parent
            if not on_persistent_mount(folder):
                raise RuntimeError(f"the SQLite database folder {folder} is not on a persistent disk: mount a disk at "
                                   "/data (DATABASE_URL=sqlite:////data/bolo.db) or set DATABASE_URL to PostgreSQL")
        return _open_sqlite(url, prepare), StorageStatus(backend="sqlite", provider="sqlite")
    provider = storage_provider(database_url)
    engine = None
    try:
        engine = _postgres_engine(url)
        Base.metadata.create_all(engine)
        warning = _secure_postgres(engine)
        sessions = _sessions(engine)
        if prepare:
            prepare(sessions)
        return sessions, StorageStatus(backend="postgres", provider=provider, detail=warning)
    except (SQLAlchemyError, ImportError, ValueError) as exc:
        if engine is not None:
            engine.dispose()
        label = "Supabase" if provider == "supabase" else "PostgreSQL"
        if require_persistent:
            raise RuntimeError(f"the {label} database at {url.host} is not reachable at startup ({_reason(exc)}); "
                               "refusing to start rather than saving visits to a temporary local file") from exc
        log.warning("%s database at %s unavailable at startup (%s); falling back to local SQLite",
                    label, url.host, _reason(exc))
        return _open_fallback(prepare, f"{label} was unavailable at startup ({type(exc).__name__}); "
                                       "visits are being saved to a local SQLite file on this server instead")


def _open_fallback(prepare: Prepare | None, detail: str) -> tuple[sessionmaker, StorageStatus]:
    try:
        target = fallback_url()
        sessions = _open_sqlite(make_url(target), prepare)
    except (SQLAlchemyError, OSError) as exc:
        log.warning("fallback SQLite file unavailable (%s); keeping visits in memory", _reason(exc))
        sessions = _open_sqlite(make_url("sqlite://"), prepare)
        detail = detail.replace("a local SQLite file", "in-memory SQLite (lost on restart)")
    else:
        log.warning("storing visits in %s", target)
    return sessions, StorageStatus(backend="sqlite", provider="sqlite", fallback=True, detail=detail)
