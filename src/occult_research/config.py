from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ExtractionProvider = Literal["ollama", "anthropic", "google"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    surreal_url: str
    surreal_namespace: str = "occult"
    surreal_database: str = "corpus"
    surreal_user: str
    surreal_pass: str

    ollama_url: str = "http://localhost:11434"
    ollama_embed_model: str = "mxbai-embed-large"
    ollama_embed_dim: int = 1024
    ollama_gen_model: str = "llama3.1:8b"

    firecrawl_api_key: str

    extraction_provider: ExtractionProvider = "ollama"
    extraction_model: str | None = None  # provider-specific override; falls back to a default per provider

    anthropic_api_key: str | None = None
    google_api_key: str | None = None

    log_level: str = "INFO"
    user_agent: str = Field(default="occult-research/0.1")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
