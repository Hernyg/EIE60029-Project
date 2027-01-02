from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="M3_",
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )
    database_url: str | None = Field(default=None, repr=False)
    migration_database_url: str | None = Field(default=None, repr=False)
    app_password: str = Field(default="", repr=False)
    owner_password: str = Field(default="", repr=False)
    db_host: str = "127.0.0.1"
    db_port: int = 55432
    db_name: str = "campus"
    # Other modules are reached over HTTP only (AGENTS.md boundaries).
    d_base_url: str = "http://127.0.0.1:8000"
    m1_base_url: str = "http://127.0.0.1:8001"
    # Placeholder: the service credential is still open (M1 proposal, SH-03).
    m1_service_token: str = Field(default="", repr=False)
    m2_base_url: str = ""
    m2_service_token: str = Field(default="", repr=False)
    http_timeout_seconds: float = Field(default=3.0, gt=0)
    # Ayman selected draft defaults on 17 November 2026; affected-owner review remains pending.
    acceptance_hours: int = Field(default=48, ge=1)
    dispatch_sla_hours: int = Field(default=4, ge=1)
    start_sla_hours: int = Field(default=24, ge=1)
    followup_days: int = Field(default=7, ge=1)
    rating_days: int = Field(default=7, ge=1)
    # 0 disables the background sweep (tests call it directly with a controllable clock).
    sweep_seconds: int = Field(default=0, ge=0)

    @property
    def migration_url(self):
        return self.migration_database_url or self.database_url

    @model_validator(mode="after")
    def derive_urls(self):
        from sqlalchemy import URL

        if self.database_url is None:
            self.database_url = URL.create(
                "postgresql+psycopg",
                username="m3_app",
                password=self.app_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        if self.migration_database_url is None and self.owner_password:
            self.migration_database_url = URL.create(
                "postgresql+psycopg",
                username="m3_owner",
                password=self.owner_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        return self
