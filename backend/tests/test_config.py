"""Gemma/Ollama configuration: the user-facing names, backward-compatible names, and the on/off switch."""
from app.config import Settings
from app.providers import registry


def test_gemma_names_from_environment(monkeypatch):
    monkeypatch.setenv("GEMMA_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434")
    monkeypatch.setenv("GEMMA_MODEL", "gemma4:e4b")
    monkeypatch.setenv("GEMMA_TIMEOUT_S", "42")
    monkeypatch.setenv("GEMMA_KEEP_ALIVE", "10m")
    s = Settings(database_url="sqlite://")
    assert (s.gemma_enabled, s.ollama_url, s.ollama_model, s.gemma_timeout_s, s.gemma_keep_alive) == (
        True, "http://host.docker.internal:11434", "gemma4:e4b", 42.0, "10m")
    p = registry.resolve(s)
    assert p.extraction_live.name == "ollama:gemma4:e4b"
    assert p.extraction_live.keep_alive == "10m" and p.live_timeout_s == 42.0


def test_old_names_still_work(monkeypatch):
    monkeypatch.setenv("GEMMA_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_URL", "http://old:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "gemma4:latest")
    s = Settings(database_url="sqlite://")
    assert (s.ollama_url, s.ollama_model) == ("http://old:11434", "gemma4:latest")


def test_defaults_point_at_local_ollama_with_gemma4(monkeypatch):
    for name in ("GEMMA_ENABLED", "OLLAMA_BASE_URL", "OLLAMA_URL", "GEMMA_MODEL", "OLLAMA_MODEL"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(database_url="sqlite://")
    assert (s.gemma_enabled, s.ollama_url, s.ollama_model) == (True, "http://localhost:11434", "gemma4:latest")


def test_gemma_disabled_means_rules_only(monkeypatch):
    monkeypatch.setenv("GEMMA_ENABLED", "false")
    assert registry.resolve(Settings(database_url="sqlite://", ollama_url="http://x:11434")).extraction_live is None
