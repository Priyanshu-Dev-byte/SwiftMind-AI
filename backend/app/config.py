"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for SwiftMind AI.

    All secrets (such as GEMINI_API_KEY and ANTHROPIC_API_KEY) must be injected
    via environment variables at runtime and are never hardcoded or baked into images.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "SwiftMind AI"
    app_version: str = "1.0.0"
    log_level: str = "INFO"

    # External services
    ollama_base_url: str = "http://ollama:11434"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_llm_model: str = "qwen2.5:1.5b"
    ollama_timeout_seconds: float = 120.0
    ollama_embed_timeout_seconds: float = 60.0

    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "swift_docs"
    qdrant_timeout_seconds: float = 10.0

    # Retrieval
    top_k: int = Field(default=5, ge=1, le=20)
    vector_size: int = 768  # nomic-embed-text dimension

    # LLM provider
    llm_provider: Literal["gemini", "anthropic", "ollama", "mock"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_timeout_seconds: float = Field(default=60.0, gt=0.0, le=300.0)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-latest"
    llm_max_tokens: int = Field(default=1024, ge=64, le=4096)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    allow_provider_override: bool = True

    # Documentation ingestion
    swift_docs_archive_url: str = (
        "https://github.com/swiftlang/swift-book/archive/refs/heads/main.tar.gz"
    )
    swift_docs_base_url: str = (
        "https://docs.swift.org/swift-book/documentation/the-swift-programming-language"
    )
    docs_cache_dir: str = "/tmp/swiftmind_docs"
    ingest_batch_size: int = Field(default=16, ge=1, le=128)
    ingest_force: bool = False
    chunk_max_chars: int = Field(default=2000, ge=400, le=8000)
    chunk_overlap_chars: int = Field(default=200, ge=0, le=1000)

    # HTTP / CORS
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
