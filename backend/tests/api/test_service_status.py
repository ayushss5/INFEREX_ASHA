"""/api/capabilities reports each service from a real check, never from configuration alone."""
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import create_app


class Up:
    def __init__(self, name, languages=None, up=True, detail=None, status=None):
        self.name, self.live, self.up, self.detail, self._status = name, True, up, detail, status
        if languages is not None:
            self.supported_languages = tuple(languages)

    async def available(self):
        return self.up

    async def status(self):
        return self._status or {"ok": self.up, "detail": self.detail}


def caps(app):
    return TestClient(app).get("/api/capabilities").json()


def test_nothing_configured(settings):
    s = caps(create_app(settings))["services"]
    assert s["api"]["ok"] is True
    assert s["database"]["ok"] is True and s["database"]["provider"] == "sqlite"
    for name in ("asr", "ollama", "gemma", "tts"):
        assert s[name]["ok"] is False and s[name]["configured"] is False, name


def test_live_services_report_their_languages_and_model(settings):
    app = create_app(settings)
    p = app.state.providers
    p.stt_live = Up("ai4bharat-indicconformer", ["hi", "bn"])
    p.tts_live = Up("ai4bharat-tts", ["hi", "bn", "en"],
                    status={"ok": True, "configured": True, "provider": "ai4bharat-tts", "model": "m",
                            "languages": ["hi", "bn", "en"], "detail": None})
    p.extraction_live = Up("ollama:gemma4:latest", status={
        "provider": "ollama", "enabled": True, "base_url": "http://ollama", "model": "gemma4:latest", "reachable": True,
        "model_installed": True, "loaded": True, "installed_gemma_models": ["gemma4:latest"], "live": True, "detail": None})
    s = caps(app)["services"]
    assert s["asr"] == {"ok": True, "configured": True, "provider": "ai4bharat-indicconformer", "languages": ["hi", "bn"],
                        "detail": None}
    assert s["ollama"]["ok"] is True and s["gemma"] == {"ok": True, "configured": True, "model": "gemma4:latest",
                                                         "installed": True, "loaded": True, "detail": None}
    assert s["tts"]["ok"] is True and s["tts"]["languages"] == ["hi", "bn", "en"]


def test_ollama_up_but_model_missing(settings):
    app = create_app(settings)
    app.state.providers.extraction_live = Up("ollama:gemma4:latest", up=False, status={
        "provider": "ollama", "enabled": True, "base_url": "http://ollama", "model": "gemma4:latest", "reachable": True,
        "model_installed": False, "loaded": False, "installed_gemma_models": [], "live": False,
        "detail": "model gemma4:latest is not installed in Ollama"})
    s = caps(app)["services"]
    assert s["ollama"]["ok"] is True
    assert s["gemma"]["ok"] is False and "not installed" in s["gemma"]["detail"]


def test_ollama_unreachable(settings):
    app = create_app(settings)
    app.state.providers.extraction_live = Up("ollama:gemma4:latest", up=False, status={
        "provider": "ollama", "enabled": True, "base_url": "http://ollama", "model": "gemma4:latest", "reachable": False,
        "model_installed": False, "loaded": False, "installed_gemma_models": [], "live": False,
        "detail": "Ollama is not reachable at http://ollama"})
    s = caps(app)["services"]
    assert s["ollama"]["ok"] is False and "not reachable" in s["ollama"]["detail"]
    assert s["gemma"]["ok"] is False


def test_a_configured_service_that_is_down_says_why(settings):
    app = create_app(settings)
    app.state.providers.stt_live = Up("ai4bharat-indicconformer", [], up=False, status={"ok": False, "detail": "model is loading"})
    s = caps(app)["services"]
    assert s["asr"]["ok"] is False and s["asr"]["configured"] is True and s["asr"]["detail"] == "model is loading"


def test_database_is_checked_with_a_query(settings):
    app = create_app(settings)

    class Broken:
        def __enter__(self):
            raise OperationalError("SELECT 1", {}, Exception("database is locked"))

        def __exit__(self, *a):
            return False
    app.state.sessions = lambda: Broken()
    s = caps(app)["services"]
    assert s["database"]["ok"] is False and s["database"]["detail"]
