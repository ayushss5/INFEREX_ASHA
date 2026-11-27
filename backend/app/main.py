from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from fastapi.staticfiles import StaticFiles

from app.api import visits, voice
from app.config import Settings
from app.db import make_sessionmaker
from app.providers.registry import resolve
from app.seed import seed_if_empty


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="Bolo ASHA", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = settings
    app.state.sessions = make_sessionmaker(settings.database_url)
    if settings.demo_seed:
        seed_if_empty(app.state.sessions)
    app.state.providers = resolve(settings)
    app.include_router(visits.router)
    app.include_router(voice.router)
    audio = Path(settings.demo_dir) / "audio"
    if audio.is_dir():
        app.mount("/demo-audio", StaticFiles(directory=audio), name="demo-audio")

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    _mount_spa(app, Path(settings.static_dir))
    return app


def _mount_spa(app: FastAPI, static: Path) -> None:
    """Serve the built frontend; unknown non-API paths fall back to index.html."""
    index = static / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or not index.exists():
            raise HTTPException(status_code=404)
        candidate = (static / path).resolve()
        if path and candidate.is_file() and static.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)
