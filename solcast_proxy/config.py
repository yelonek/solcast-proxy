"""Configuration via pydantic-settings."""

from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    cache_ttl_hours: float = 4.0
    max_stale_hours: float = 24.0
    db_path: str = "/data/cache.db"
    http_timeout_s: float = 15.0
    http_retries: int = 3
    history_retention_days: int = 30
    refresh_interval_hours: float = 4.0
    refresh_site_id: Optional[str] = None
    refresh_api_key: Optional[str] = None


settings = Settings()
