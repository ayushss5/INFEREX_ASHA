from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


def _default_dir(name: str) -> str:
    """Repo layout in development; /app/<name> inside the container."""
    container = Path("/app") / name
    return str(container if container.exists() else ROOT / name)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", populate_by_name=True)

    # production: refuse to start on storage that would lose visits, without a supervisor password, or with a
    # signing key that would not survive a restart. development (default): local fallbacks, open supervisor routes.
    app_env: Literal["development", "production"] = Field("development", validation_alias=AliasChoices("APP_ENV", "app_env"))
    # HTTP Basic password for the supervisor view, the all-records list, the worker list and the CSV export
    supervisor_password: str | None = Field(None, validation_alias=AliasChoices("SUPERVISOR_PASSWORD", "supervisor_password"))
    extraction_provider: Literal["auto", "rules", "ollama", "cloud", "judge"] = "auto"
    cloud_gemma_gateway_url: str | None = None
    # --- Gemma 4 through Ollama (runs natively on the host; never inside the image) ---
    # On by default: if Ollama or the model is not there, a 2 s probe fails and the app stays in labelled demo mode.
    gemma_enabled: bool = Field(True, validation_alias=AliasChoices("GEMMA_ENABLED", "gemma_enabled"))
    # Native development talks to localhost; docker-compose.yml sets http://host.docker.internal:11434.
    ollama_url: str | None = Field(
        "http://localhost:11434", validation_alias=AliasChoices("OLLAMA_BASE_URL", "OLLAMA_URL", "ollama_url"))
    # chosen by benchmark/RESULTS.md (Gemma 4 vs Qwen3-8B); must match `ollama list`
    ollama_model: str = Field("gemma4:latest", validation_alias=AliasChoices("GEMMA_MODEL", "OLLAMA_MODEL", "ollama_model"))
    gemma_timeout_s: float = Field(30.0, validation_alias=AliasChoices("GEMMA_TIMEOUT_S", "gemma_timeout_s"))
    gemma_keep_alive: str = Field("30m", validation_alias=AliasChoices("GEMMA_KEEP_ALIVE", "gemma_keep_alive"))
    # optional bearer tokens for model services hosted elsewhere (behind a proxy, or the sidecars' own ASR/TTS_API_KEY)
    ollama_api_key: str | None = Field(None, validation_alias=AliasChoices("OLLAMA_API_KEY", "ollama_api_key"))
    asr_api_key: str | None = Field(None, validation_alias=AliasChoices("ASR_API_KEY", "asr_api_key"))
    tts_api_key: str | None = Field(None, validation_alias=AliasChoices("TTS_API_KEY", "tts_api_key"))
    sarvam_api_key: str | None = None
    # AI4Bharat IndicConformer speech recognition sidecar (asr/), run natively on the host; unset = scripted demo speech
    asr_url: str | None = None
    asr_timeout_s: float = 45.0  # below the browser's 60 s limit so the fallback message reaches the worker
    # AI4Bharat text-to-speech sidecar (tts/), run natively on the host; unset = questions are shown, not spoken
    tts_url: str | None = None
    tts_timeout_s: float = 120.0  # a long read-back is synthesised sentence by sentence on the host's CPU/GPU
    # SQLite by default (no secrets needed). A postgres:// / postgresql:// URL (e.g. Supabase) switches to Postgres.
    database_url: str = "sqlite:////data/bolo.db"
    # Signs read-backs and confirmations (engine/confirmation.py). Unset: a key file beside the SQLite database, or
    # in DATA_DIR (the container's persistent volume). Set it for PostgreSQL, Render, or more than one host.
    confirmation_secret: str | None = Field(None, validation_alias=AliasChoices("CONFIRMATION_SECRET", "confirmation_secret"))
    data_dir: str = Field("/data", validation_alias=AliasChoices("DATA_DIR", "data_dir"))
    demo_seed: bool = True
    static_dir: str = "/app/static"
    languages_dir: str = _default_dir("languages")
    demo_dir: str = _default_dir("demo")
