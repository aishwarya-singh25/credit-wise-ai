"""Centralized application settings, loaded from environment variables / .env.

Keeping all configuration in one pydantic-settings object means every module
imports `settings` instead of calling `os.environ` directly, which makes the
app easy to reconfigure per-environment (local, docker, staging, prod).
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchored to this file's location (repo_root/backend/app/core/config.py),
# not to the process's working directory. A relative "env_file" path is
# resolved against cwd, which silently breaks (falls back to defaults, no
# error) whenever a command is run from anywhere other than the repo root —
# e.g. `uvicorn app.main:app` or `alembic upgrade head` run from `backend/`,
# which is the normal way to run them, while `.env` lives at the repo root.
_REPO_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_REPO_ROOT_ENV_FILE, extra="ignore")

    # --- App ---
    app_env: Literal["local", "docker", "production"] = "local"
    api_prefix: str = "/api"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # --- Database ---
    database_url: str = (
        "postgresql+asyncpg://creditwise:creditwise@localhost:5432/creditwise"
    )

    # --- Auth ---
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    admin_seed_email: str = "admin@creditwise.ai"
    admin_seed_password: str = "change-me-in-env"

    # --- LLM providers ---
    # The main chat agent runs on OpenAI gpt-4o-mini for cost (see
    # DECISIONS.md §10). Anthropic is kept for the guardrail classifiers and
    # the LLM-judge, where the call volume is lower and stricter
    # instruction-following matters more than raw cost.
    anthropic_api_key: str = ""
    anthropic_guardrail_model: str = "claude-fable-5"
    anthropic_judge_model: str = "claude-opus-5"

    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dims: int = 1536
    openai_stt_model: str = "whisper-1"

    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"  # default ElevenLabs voice

    # --- Conversation guardrails ---
    max_exchanges_per_conversation: int = 20
    rag_top_k: int = 6
    conversation_history_window: int = 12  # messages kept in the LLM context window


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
