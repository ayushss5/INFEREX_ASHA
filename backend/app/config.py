from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


def _default_dir(name: str) -> str:
    """Repo layout in development; /app/<name> inside the container."""
    container = Path("/app") / name
    return str(container if container.exists() else ROOT / name)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    extraction_provider: Literal["auto", "rules", "ollama"] = "auto"
    ollama_url: str | None = None
    ollama_model: str = "qwen3:8b"
    sarvam_api_key: str | None = None
    database_url: str = "sqlite:////data/bolo.db"
    demo_seed: bool = True
    static_dir: str = "/app/static"
    languages_dir: str = _default_dir("languages")
    demo_dir: str = _default_dir("demo")
