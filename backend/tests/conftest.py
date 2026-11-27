import pytest

from app.config import Settings
from app.lang.packs import load_pack


@pytest.fixture
def settings(tmp_path):
    return Settings(database_url="sqlite://", static_dir=str(tmp_path / "nostatic"), demo_seed=False)


@pytest.fixture
def hi():
    return load_pack("hi")


@pytest.fixture
def bn():
    return load_pack("bn")


@pytest.fixture
def en():
    return load_pack("en")


@pytest.fixture(autouse=True)
def _no_live_gemma(monkeypatch):
    """Tests are hermetic: never reach a real Ollama on the developer's machine unless a test enables it explicitly."""
    monkeypatch.setenv("GEMMA_ENABLED", "false")
