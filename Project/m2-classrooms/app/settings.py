from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="M2_")

    database_url: str = Field(
        default="postgresql+psycopg://m2:m2-local@127.0.0.1:55433/m2", repr=False
    )
    migration_database_url: str | None = Field(default=None, repr=False)
    d_base_url: str = "http://127.0.0.1:8000"
    d_service_token: SecretStr = SecretStr("")
    m1_base_url: str = "http://127.0.0.1:8001"
    m1_service_token: SecretStr = SecretStr("")
    m3_service_token: SecretStr = SecretStr("")
    coordination_secret: SecretStr = SecretStr("")
    m1_repair_cancel_supported: bool = False
    http_timeout_seconds: float = Field(default=3, gt=0)
    sweep_seconds: int = Field(default=60, ge=0)
    deadline_mode: Literal["development", "working_hours"] = "development"
    timeout_actor_id: str = Field(default="m2-timeout", min_length=1, max_length=64)
