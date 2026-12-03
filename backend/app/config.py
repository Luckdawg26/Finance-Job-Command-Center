from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./finance_jobs.db"
    redis_url: str = "redis://localhost:6379/0"
    local_data_dir: str = "/app/data/local"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    scheduled_discovery_enabled: bool = False
    discovery_interval_hours: int = 4
    default_min_hourly_rate: float = 100.0
    default_min_annual_base: float = 208000.0
    default_hybrid_zip: str = "30642"
    default_hybrid_radius_miles: int = 70
    potential_min_match_score: float = 50.0
    application_submission_mode: str = "review_first"
    gmail_imap_username: str = ""
    gmail_app_password: SecretStr | None = None
    gmail_imap_mailbox: str = "JobAlerts"
    gmail_imap_host: str = "imap.gmail.com"
    gmail_imap_port: int = 993
    gmail_poll_enabled: bool = False
    gmail_max_messages: int = 50
    sec_user_agent: str = ""
    sec_watch_enabled: bool = False
    sec_signal_lookback_days: int = 90
    adzuna_app_id: str = ""
    adzuna_app_key: SecretStr | None = None
    adzuna_country: str = "us"
    adzuna_results_per_page: int = 50
    adzuna_max_days_old: int = 14
    trigger_scan_scheduled: bool = True
    trigger_scan_hour: int = 6
    trigger_exclude_ciks: str = "1082733"

    @property
    def gmail_ready(self) -> bool:
        return bool(self.gmail_poll_enabled and self.gmail_imap_username and self.gmail_app_password)

    @property
    def sec_ready(self) -> bool:
        return bool(self.sec_watch_enabled and self.sec_user_agent.strip())

    @property
    def gmail_configured(self) -> bool:
        return bool(self.gmail_imap_username and self.gmail_app_password)

    @property
    def adzuna_ready(self) -> bool:
        return bool(self.adzuna_app_id and self.adzuna_app_key)

    @property
    def seed_profile_path(self) -> Path:
        return Path(self.local_data_dir) / "mark_lucky_profile.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
