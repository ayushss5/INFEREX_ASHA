from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_client(tmp_path, **kw):
    return TestClient(create_app(Settings(database_url="sqlite://", static_dir=str(tmp_path / "nostatic"), **kw)))


def test_health_ok(tmp_path):
    assert make_client(tmp_path).get("/api/health").json() == {"ok": True, "database": "ok"}


def test_spa_fallback_serves_index(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<title>Bolo ASHA</title>")
    client = TestClient(create_app(Settings(database_url="sqlite://", static_dir=str(static))))
    assert "Bolo ASHA" in client.get("/").text
    assert "Bolo ASHA" in client.get("/supervisor").text
    assert client.get("/api/nope").status_code == 404
