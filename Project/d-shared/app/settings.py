from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="D_",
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
    csrf_secret: str = Field(default="", repr=False)
    origin: str = "http://127.0.0.1:8000"
    m3_base_url: str = "http://127.0.0.1:8002"
    m1_base_url: str = "http://127.0.0.1:8001"
    m2_base_url: str = "http://127.0.0.1:8003"
    working_calendar_file: Path | None = None
    working_calendar_required: bool = False
    # EIE-69: secret M2 sends in X-Service-Token. Empty rejects every M2 service call.
    m2_service_token: str = Field(default="", repr=False)
    m1_service_token: str = Field(default="", repr=False)
    m3_service_token: str = Field(default="", repr=False)
    notification_capture: bool = False
    smtp_config_file: Path | None = None
    environment: str = "local"
    secure_cookies: bool = False
    session_seconds: int = Field(default=604800, ge=60)
    login_limit: int = Field(default=5, ge=1)
    ip_login_limit: int = Field(default=30, ge=1)
    login_window_seconds: int = Field(default=60, ge=1)

    @property
    def migration_url(self):
        return self.migration_database_url or self.database_url

    @model_validator(mode="after")
    def safe_environment(self):
        from sqlalchemy import URL

        if self.database_url is None:
            self.database_url = URL.create(
                "postgresql+psycopg",
                username="d_app",
                password=self.app_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        if self.migration_database_url is None and self.owner_password:
            self.migration_database_url = URL.create(
                "postgresql+psycopg",
                username="d_owner",
                password=self.owner_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        tokens = {
            "D_M1_SERVICE_TOKEN": self.m1_service_token,
            "D_M2_SERVICE_TOKEN": self.m2_service_token,
            "D_M3_SERVICE_TOKEN": self.m3_service_token,
        }
        for name, token in tokens.items():
            if token and len(token) < 32:
                raise ValueError(f"{name} must have at least 32 random characters")
        configured = [token for token in tokens.values() if token]
        if len(configured) != len(set(configured)):
            raise ValueError("Configure a distinct token for each service")
        if self.notification_capture and self.environment != "local":
            raise ValueError("Synthetic notification capture requires local development")
        if self.environment != "local" and not self.secure_cookies:
            raise ValueError("Secure cookies are required outside local development")
        return self
