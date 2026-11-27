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
    ollama_model: str = "gemma4:latest"  # chosen by benchmark/RESULTS.md (Gemma 4 vs Qwen3-8B)
    sarvam_api_key: str | None = None
    # AI4Bharat IndicConformer speech recognition sidecar (asr/), run natively on the host; unset = scripted demo speech
    asr_url: str | None = None
    asr_timeout_s: float = 45.0  # below the browser's 60 s limit so the fallback message reaches the worker
    # SQLite by default (no secrets needed). A postgres:// / postgresql:// URL (e.g. Supabase) switches to Postgres.
    database_url: str = "sqlite:////data/bolo.db"
    demo_seed: bool = True
    static_dir: str = "/app/static"
    languages_dir: str = _default_dir("languages")
    demo_dir: str = _default_dir("demo")
