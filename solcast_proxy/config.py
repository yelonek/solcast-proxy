"""Configuration via pydantic-settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    solcast_api_key: str
    solcast_site_id: str
    refresh_interval_hours: float = 4.0
    cache_ttl_hours: float = 4.0
    max_stale_hours: float = 24.0
    db_path: str = "/data/cache.db"
    http_timeout_s: float = 15.0
    http_retries: int = 3
    history_retention_days: int = 30

    @property
    def solcast_url(self) -> str:
        """Construct the full Solcast API URL from the site ID."""
        return f"https://api.solcast.com.au/rooftop_sites/{self.solcast_site_id}/forecasts"


settings = Settings()

