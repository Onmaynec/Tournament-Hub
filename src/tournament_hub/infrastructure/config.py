from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tournament_hub.domain.enums import VodProvider


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Tournament Hub"
    app_env: str = "development"
    app_debug: bool = False
    app_secret_key: str = Field(default="development-only-change-me", min_length=16)
    database_url: str = "sqlite+aiosqlite:///./tournament_hub.sqlite3"
    redis_url: str = "redis://localhost:6379/0"
    api_base_url: str = "http://localhost:8000/api/v1"
    public_base_url: str = "http://localhost"
    jwt_algorithm: str = "HS256"
    jwt_access_minutes: int = 30
    jwt_refresh_days: int = 14
    telegram_bot_token: str = ""
    discord_bot_token: str = ""
    discord_client_id: str = ""
    discord_client_secret: str = ""
    discord_redirect_uri: str = "http://localhost/api/v1/auth/discord/callback"
    discord_oauth_scopes: str = "identify guilds"
    oauth_allowed_redirects: str = "http://localhost,http://localhost:5173"
    oauth_state_ttl_seconds: int = 600
    auth_cookie_secure: bool = False
    auth_cookie_domain: str | None = None
    bot_service_token: str = "development-bot-service-token"
    link_code_ttl_seconds: int = 600
    delivery_queue_name: str = "tournament-hub:delivery"
    discord_automation_queue_name: str = "tournament-hub:discord-automation"
    delivery_max_attempts: int = 5
    delivery_poll_seconds: int = 5
    sla_scheduler_enabled: bool = True
    sla_scheduler_interval_seconds: int = 30
    sla_check_in_grace_seconds: int = 300
    sla_start_delay_seconds: int = 600
    sla_long_pause_seconds: int = 300
    sla_broadcast_offline_seconds: int = 120
    slo_snapshot_enabled: bool = True
    slo_snapshot_interval_seconds: int = 300
    slo_snapshot_retention_days: int = 90
    provider_webhook_secret_twitch: str = ""
    provider_webhook_secret_youtube: str = ""
    provider_webhook_secret_kick: str = ""
    provider_webhook_secret_vk: str = ""
    provider_webhook_secret_custom: str = ""
    provider_webhook_tolerance_seconds: int = 300
    provider_adapter_modules: str = ""
    clip_worker_poll_seconds: int = 3
    clip_worker_max_attempts: int = 5
    clip_worker_lease_seconds: int = 60
    clip_worker_retry_base_seconds: int = 5
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "Tournament Hub <noreply@localhost>"
    cors_origins: str = "http://localhost,http://localhost:5173"
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip() for value in self.cors_origins.split(",") if value.strip()]

    @property
    def oauth_allowed_redirect_set(self) -> set[str]:
        return {
            value.strip().rstrip("/")
            for value in self.oauth_allowed_redirects.split(",")
            if value.strip()
        }

    def provider_webhook_secret(self, provider: VodProvider) -> str:
        return {
            VodProvider.TWITCH: self.provider_webhook_secret_twitch,
            VodProvider.YOUTUBE: self.provider_webhook_secret_youtube,
            VodProvider.KICK: self.provider_webhook_secret_kick,
            VodProvider.VK: self.provider_webhook_secret_vk,
            VodProvider.CUSTOM: self.provider_webhook_secret_custom,
        }[provider]


@lru_cache
def get_settings() -> Settings:
    return Settings()
