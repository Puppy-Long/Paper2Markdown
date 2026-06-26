from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Non-secret application configuration.

    API credentials deliberately do not belong here. They are supplied for one run
    by the user and are never serialized by the application.
    """

    model_config = SettingsConfigDict(
        env_prefix="P2M_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Paper2Markdown"
    version: str = "0.2.0"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    runtime_dir: Path = Path("runtime")
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    mineru_base_url: str = "https://mineru.net/api/v4"
    mineru_model_version: str = "vlm"
    openalex_base_url: str = "https://api.openalex.org"
    unpaywall_base_url: str = "https://api.unpaywall.org/v2"
    contact_email: str | None = None
    request_timeout_seconds: int = Field(default=90, ge=5)
    request_max_retries: int = Field(default=3, ge=1, le=8)
    request_backoff_seconds: float = Field(default=1.5, ge=0)
    bypass_system_proxies: bool = True
    mineru_poll_interval_seconds: int = Field(default=5, ge=1)
    mineru_max_poll_attempts: int = Field(default=60, ge=1)
    max_upload_mb: int = Field(default=50, ge=1)
    pipeline_concurrency: int = Field(default=2, ge=1)
    similar_paper_concurrency: int = Field(default=3, ge=1)
    comparison_threshold: float = Field(default=0.20, ge=0, le=1)
    reference_similarity_threshold: float = Field(default=0.08, ge=0, le=1)
    reference_top_k: int = Field(default=10, ge=1, le=100)
    related_work_limit: int = Field(default=10, ge=0, le=100)
    max_relevant_papers: int = Field(default=20, ge=0, le=20)
    pdf_download_timeout_seconds: int = Field(default=45, ge=5)

    @property
    def runs_dir(self) -> Path:
        return self.runtime_dir / "runs"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
