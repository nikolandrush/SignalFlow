"""Central application configuration, loaded from environment / .env.

All values that the spec explicitly forbids hardcoding (model tags, scheduler
times, GPU layout, embedding dimension) live here as configurable settings,
never as literals in business logic.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SIGNALFLOW_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")

    # PostgreSQL
    db_host: str = Field(default="localhost")
    db_port: int = Field(default=5432)
    db_name: str = Field(default="signalflow")
    db_user: str = Field(default="signalflow")
    db_password: str = Field(default="")
    db_pool_size: int = Field(default=10)

    # Qdrant
    qdrant_url: str = Field(default="http://localhost:6333")
    qdrant_api_key: str | None = Field(default=None)

    # LLM / Ollama gateway (adapter-based — see llm_gateway package)
    ollama_base_url: str = Field(default="http://localhost:11434")
    llm_provider: str = Field(default="ollama")
    model_triage: str = Field(default="")
    model_fast: str = Field(default="")
    model_heavy: str = Field(default="")
    model_embedding: str = Field(default="")
    embedding_dim: int = Field(default=1024)

    # GPU / model manager
    gpu_ids: str = Field(default="0")
    gpu_vram_mb: str = Field(default="")

    # Scheduler
    scheduler_timezone: str = Field(default="UTC")
    scheduler_run_times: str = Field(default="02:00,13:30")

    # Observability
    otel_exporter_endpoint: str = Field(default="http://localhost:4317")
    jaeger_endpoint: str = Field(default="http://localhost:14268/api/traces")
    prometheus_port: int = Field(default=9090)

    # API
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def scheduler_run_times_list(self) -> list[str]:
        return [t.strip() for t in self.scheduler_run_times.split(",") if t.strip()]

    @property
    def gpu_ids_list(self) -> list[int]:
        return [int(x.strip()) for x in self.gpu_ids.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
