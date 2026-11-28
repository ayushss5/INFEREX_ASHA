import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text as sql
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.api import visits, voice
from app.api.auth import require_supervisor
from app.config import Settings
from app.db import open_storage
from app.engine.confirmation import Confirmations, load_key
from app.providers.registry import resolve
from app.seed import ensure_workers, seed_if_empty

log = logging.getLogger("bolo.storage")
STORAGE_ERRORS = (OperationalError, InterfaceError, PoolTimeoutError)


def _configure_logging() -> None:
    """uvicorn configures only its own loggers; make the app's INFO lines (incl. per-request inference records) visible."""
    bolo = logging.getLogger("bolo")
    if not bolo.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
        bolo.addHandler(handler)
    bolo.setLevel(logging.INFO)


def create_app(settings: Settings | None = None) -> FastAPI:
    _configure_logging()
    settings = settings or Settings()
    production = settings.app_env == "production"
    if production and not settings.supervisor_password:
        raise RuntimeError("SUPERVISOR_PASSWORD must be set in production: supervisor records and the CSV export "
                           "would otherwise be open to anyone with the address")
    app = FastAPI(title="Bolo ASHA", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = settings

    def prepare(sessions) -> None:
        if settings.demo_seed:
            seed_if_empty(sessions)
        ensure_workers(sessions)

    app.state.sessions, app.state.storage = open_storage(settings.database_url, prepare, require_persistent=production)
    with app.state.sessions() as session:
        database = session.get_bind().url  # the database actually in use, after any fallback
    key, source = load_key(settings.confirmation_secret, database, settings.data_dir, require_persistent=production)
    app.state.confirmations = Confirmations(key)
    logging.getLogger("bolo.confirmation").info("read-backs and confirmations are signed with the key from %s", source)
    for error in STORAGE_ERRORS:
        app.add_exception_handler(error, _storage_unavailable)
    app.state.providers = resolve(settings)
    app.include_router(visits.router)
    app.include_router(voice.router)
    audio = Path(settings.demo_dir) / "audio"
    if audio.is_dir():
        app.mount("/demo-audio", StaticFiles(directory=audio), name="demo-audio")

    @app.get("/api/health")
    def health():
        """Liveness for Render / Docker: the app answers and its database answers a query."""
        try:
            with app.state.sessions() as session:
                session.execute(sql("SELECT 1"))
        except Exception as exc:  # never the URL or password: only what kind of failure
            log.warning("health check: database did not answer (%s)", type(exc).__name__)
            return JSONResponse({"ok": False, "database": type(exc).__name__}, status_code=503)
        return {"ok": True, "database": "ok"}

    if settings.supervisor_password:
        log.info("supervisor routes need the supervisor password")
    else:
        log.warning("SUPERVISOR_PASSWORD is not set: supervisor records and the CSV export are open (development only)")
    _mount_spa(app, Path(settings.static_dir))
    return app


async def _storage_unavailable(request: Request, exc: Exception) -> JSONResponse:
    """The database is down or unreachable: 503, so the ASHA app keeps the visit queued and retries."""
    orig = getattr(exc, "orig", None) or exc
    log.warning("storage unavailable during %s %s: %s", request.method, request.url.path, type(orig).__name__)
    return JSONResponse({"detail": "storage unavailable, try again"}, status_code=503)


def _mount_spa(app: FastAPI, static: Path) -> None:
    """Serve the built frontend; unknown non-API paths fall back to index.html."""
    index = static / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request):
        if path == "supervisor" or path.startswith("supervisor/"):
            require_supervisor(request)
        if path.startswith("api/") or not index.exists():
            raise HTTPException(status_code=404)
        candidate = (static / path).resolve()
        if path and candidate.is_file() and static.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)
