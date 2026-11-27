import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.extract_ollama import OllamaExtractor

URL = "http://ollama:11434"


def extractor(tags=None, ps=None, fail=False, model="gemma4:latest"):
    def handler(r):
        if fail:
            raise httpx.ConnectError("refused")
        if r.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": n} for n in (tags or [])]})
        if r.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": n} for n in (ps or [])]})
        return httpx.Response(404)
    return OllamaExtractor(URL, model, transport=httpx.MockTransport(handler))


async def test_status_live_and_loaded():
    s = await extractor(tags=["gemma4:latest", "qwen3:8b"], ps=["gemma4:latest"]).status()
    assert s == {"provider": "ollama", "enabled": True, "base_url": URL, "model": "gemma4:latest", "reachable": True,
                 "model_installed": True, "loaded": True, "installed_gemma_models": ["gemma4:latest"], "live": True, "detail": None}


async def test_status_model_missing_names_what_is_installed():
    s = await extractor(tags=["gemma4:e4b", "qwen3:8b"], ps=[]).status()
    assert s["live"] is False and s["reachable"] is True and s["model_installed"] is False
    assert s["installed_gemma_models"] == ["gemma4:e4b"]
    assert s["detail"] == "model gemma4:latest is not installed in Ollama (installed Gemma models: gemma4:e4b)"


async def test_status_unreachable():
    s = await extractor(fail=True).status()
    assert s["live"] is False and s["reachable"] is False and s["loaded"] is False
    assert s["detail"] == f"Ollama is not reachable at {URL}"


def test_health_endpoint_when_disabled(settings):
    r = TestClient(create_app(settings)).get("/api/health/extraction").json()
    assert r["provider"] == "rules" and r["enabled"] is False and r["live"] is False
    assert "GEMMA_ENABLED" in r["detail"]


def test_health_endpoint_reports_live_provider(settings):
    client = TestClient(create_app(settings))
    client.app.state.providers.extraction_live = extractor(tags=["gemma4:latest"], ps=[])
    r = client.get("/api/health/extraction").json()
    assert r["live"] is True and r["model"] == "gemma4:latest" and r["loaded"] is False
