"""Production mode (APP_ENV=production): never start on storage that would lose visits, never leave supervisor data
open, and say why in the log. Development behaviour is unchanged."""
import base64
import socket

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import Settings
from app.engine.confirmation import load_key
from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor
from app.providers.stt_indicconformer import IndicConformerSTT
from app.providers.tts_ai4bharat import AI4BharatTTS
from sqlalchemy.engine import make_url

PASSWORD = "correct horse battery staple"


def _closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def prod(tmp_path, **kw):
    values = dict(app_env="production", database_url=f"sqlite:///{tmp_path}/bolo.db", data_dir=str(tmp_path),
                  static_dir=str(tmp_path / "static"), demo_seed=False, supervisor_password=PASSWORD,
                  confirmation_secret="s" * 32)
    values.update(kw)
    return Settings(**values)


@pytest.fixture
def mounted(monkeypatch):
    """Pretend the test's temp folder is a mounted persistent disk (as /data is on Render or under Docker)."""
    monkeypatch.setattr(db, "on_persistent_mount", lambda path: True)


# --- storage ---

def test_production_refuses_a_sqlite_file_that_is_not_on_a_mounted_disk(tmp_path):
    with pytest.raises(RuntimeError, match="persistent disk"):
        create_app(prod(tmp_path))


def test_production_refuses_in_memory_sqlite(tmp_path, mounted):
    with pytest.raises(RuntimeError, match="persistent"):
        create_app(prod(tmp_path, database_url="sqlite://"))


def test_production_starts_on_a_mounted_disk(tmp_path, mounted):
    assert TestClient(create_app(prod(tmp_path))).get("/api/health").status_code == 200


def test_production_never_falls_back_when_postgres_is_unreachable(tmp_path, mounted):
    url = f"postgresql://bolo:pw@127.0.0.1:{_closed_port()}/bolo"
    with pytest.raises(RuntimeError, match="not reachable"):
        create_app(prod(tmp_path, database_url=url))


def test_development_still_falls_back_with_a_visible_notice(tmp_path):
    url = f"postgresql://bolo:pw@127.0.0.1:{_closed_port()}/bolo"
    app = create_app(Settings(database_url=url, data_dir=str(tmp_path), static_dir=str(tmp_path / "x"), demo_seed=False))
    assert app.state.storage.fallback is True


def test_production_needs_a_signing_key_that_survives_restarts(tmp_path):
    with pytest.raises(RuntimeError, match="CONFIRMATION_SECRET"):
        load_key(None, make_url("postgresql://u:p@db.example.org/bolo"), str(tmp_path / "missing"), require_persistent=True)
    key, source = load_key("x" * 32, make_url("postgresql://u:p@db.example.org/bolo"), None, require_persistent=True)
    assert source == "CONFIRMATION_SECRET"


def test_production_needs_a_supervisor_password(tmp_path, mounted):
    with pytest.raises(RuntimeError, match="SUPERVISOR_PASSWORD"):
        create_app(prod(tmp_path, supervisor_password=None))


# --- health ---

def test_health_checks_the_database(tmp_path, mounted):
    app = create_app(prod(tmp_path))
    c = TestClient(app)
    assert c.get("/api/health").json() == {"ok": True, "database": "ok"}

    class Broken:
        def __enter__(self):
            raise OSError("disk gone")

        def __exit__(self, *a):
            return False
    app.state.sessions = lambda: Broken()
    r = c.get("/api/health")
    assert r.status_code == 503 and r.json()["ok"] is False


# --- supervisor authentication ---

def auth(user="supervisor", password=PASSWORD):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


@pytest.fixture
def secured(tmp_path):
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "index.html").write_text("<!doctype html><title>Bolo</title>")
    return TestClient(create_app(Settings(database_url="sqlite://", static_dir=str(tmp_path / "static"), demo_seed=True,
                                          supervisor_password=PASSWORD)))


@pytest.mark.parametrize("path", ["/api/visits", "/api/visits.csv", "/api/workers", "/supervisor"])
def test_supervisor_data_needs_the_password(secured, path):
    r = secured.get(path)
    assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Basic")
    assert secured.get(path, headers=auth(password="wrong")).status_code == 401
    assert secured.get(path, headers=auth()).status_code == 200


def test_the_worker_app_keeps_working_without_the_supervisor_password(secured):
    assert secured.get("/").status_code == 200
    w = secured.post("/api/workers", json={"display_name": "कविता", "village": "", "language": "hi"}).json()
    assert secured.get(f"/api/workers/{w['id']}").json()["display_name"] == "कविता"
    assert secured.get("/api/workers/w-unknown").status_code == 404
    assert secured.get(f"/api/visits?worker_id={w['id']}").status_code == 200
    assert secured.get(f"/api/incentives?worker_id={w['id']}").status_code == 200
    assert secured.get("/api/capabilities").json()["supervisor_auth"] is True


def test_without_a_password_supervisor_routes_stay_open_in_development(tmp_path):
    c = TestClient(create_app(Settings(database_url="sqlite://", static_dir=str(tmp_path / "x"), demo_seed=False)))
    assert c.get("/api/visits").status_code == 200
    assert c.get("/api/capabilities").json()["supervisor_auth"] is False


# --- remote AI services: optional bearer keys ---

async def test_remote_services_receive_their_api_keys():
    seen = []

    def handler(r):
        seen.append((r.url.path, r.headers.get("authorization")))
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:latest"}]})
        return httpx.Response(200, json={"ok": True, "loaded": True, "languages": ["hi"], "models": []})
    t = httpx.MockTransport(handler)
    await OllamaExtractor("http://gpu", "gemma4:latest", transport=t, api_key="k-ollama").status()
    await IndicConformerSTT("http://asr", 5, transport=t, api_key="k-asr").available()
    await AI4BharatTTS("http://tts", 5, transport=t, api_key="k-tts").available()
    assert {h for _, h in seen} == {"Bearer k-ollama", "Bearer k-asr", "Bearer k-tts"}


async def test_no_key_means_no_header():
    seen = []
    t = httpx.MockTransport(lambda r: (seen.append(r.headers.get("authorization")), httpx.Response(200, json={}))[1])
    await IndicConformerSTT("http://asr", 5, transport=t).available()
    assert seen == [None]


async def test_a_refused_ollama_key_is_reported_as_such_not_as_a_missing_model():
    t = httpx.MockTransport(lambda r: httpx.Response(401, json={"detail": "missing or wrong API key"}))
    ex = OllamaExtractor("http://gpu", "gemma4:latest", transport=t, api_key="wrong")
    status = await ex.status()
    assert status["live"] is False and "OLLAMA_API_KEY" in status["detail"]
    assert await ex.available() is False
