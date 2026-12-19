"""Application settings loaded from environment variables and .env files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = ROOT_DIR / "data"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,http://127.0.0.1:3000,"
    "http://localhost:1420,http://127.0.0.1:1420,"
    "http://tauri.localhost,https://tauri.localhost,tauri://localhost"
)


class Settings(BaseSettings):
    """Runtime configuration. Environment variables override .env values."""

    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ULTIMATE AUTO VIDEO STUDIO"
    app_version: str = "0.1.0"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = f"sqlite:///{DATA_DIR / 'satset.db'}"
    cors_origins: str = DEFAULT_CORS_ORIGINS
    thumbnail_dir: Path = DATA_DIR / "thumbnails"
    audio_cache_dir: Path = DATA_DIR / "audio-cache"
    render_output_dir: Path = DATA_DIR / "renders"
    render_output_max_bytes: int = 2 * 1024 * 1024 * 1024
    render_stall_timeout_seconds: float = 120.0
    device_command_timeout_seconds: float = 900.0
    device_command_reclaim_interval_seconds: float = 30.0
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None
    asset_scan_max_files: int = 2000
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str = (
        "http://127.0.0.1:8000/api/v1/youtube/oauth/callback"
    )
    youtube_token_key: str | None = None
    youtube_poll_seconds: float = 5.0
    youtube_upload_timeout_seconds: float = 300.0
    auth_secret: str = "dev-insecure-auth-secret-change-me"
    auth_token_ttl_hours: int = 24
    auth_required: bool = False
    license_secret: str | None = None
    license_trial_days: int = 14


    @property
    def environment(self) -> str:
        return self.app_env

    @property
    def auth_enforced(self) -> bool:
        """Require Bearer auth in every environment except development and test."""
        env = self.environment.strip().lower()
        return self.auth_required or env not in {"development", "test"}

    @property
    def youtube_oauth_configured(self) -> bool:
        return bool(self.google_oauth_client_id and self.google_oauth_client_secret)

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",")]
        return [origin for origin in origins if origin]


def get_settings() -> Settings:
    return _cached_settings()


@lru_cache
def _cached_settings() -> Settings:
    return Settings()
