from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="M1_",
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )
    database_url: str | None = Field(default=None, repr=False)
    migration_database_url: str | None = Field(default=None, repr=False)
    app_password: str = Field(default="", repr=False)
    owner_password: str = Field(default="", repr=False)
    db_host: str = "127.0.0.1"
    db_port: int = 55432
    db_name: str = "campus_m1"
    # D is reached over HTTP only (AGENTS.md boundaries).
    d_base_url: str = "http://127.0.0.1:8000"
    http_timeout_seconds: float = Field(default=3.0, gt=0)
    d_service_token: str = Field(default="", repr=False)
    notification_poll_seconds: int = Field(default=30, ge=0)
    # Service credentials for M2/M3 restriction calls. SH-03 has not agreed a mechanism; these
    # shared secrets are an MVP stand-in. An empty value disables that caller (fail closed).
    m2_service_token: str = Field(default="", repr=False)
    m3_service_token: str = Field(default="", repr=False)
    # Booking policy values from Notes/requirements/m1-seat-booking.md (M1-R02, M1-R03, P-01,
    # P-09). Proposals are not agreed; they are settings so they can change without code edits.
    time_zone: str = "Asia/Shanghai"
    max_duration_hours: int = Field(default=4, ge=1, le=24)
    booking_window_hours: int = Field(default=72, ge=1)
    max_active_bookings: int = Field(default=2, ge=1)
    # M1-R12 (proposal): charged minutes allowed in any rolling window of this many hours.
    allowance_minutes: int = Field(default=480, ge=1)
    allowance_window_hours: int = Field(default=24, ge=1)
    cancel_grace_minutes: int = Field(default=15, ge=0)
    # Attendance (M1-R05..R07, P-06, P-07). Check-in is open from `check_in_opens_minutes`
    # before the start until `no_show_after_minutes` after it (exclusive); after that the
    # sweep marks the booking a no-show. Room codes are derived from this secret; an empty
    # secret disables check-in (fail closed).
    check_in_secret: str = Field(default="", repr=False)
    check_in_opens_minutes: int = Field(default=10, ge=0)
    no_show_after_minutes: int = Field(default=15, ge=1)
    # Wrong room codes allowed per booking before check-in is refused (PR 19 review, P-07).
    check_in_max_failures: int = Field(default=5, ge=1)
    # Escalating bans (M1-R11, requested policy): marks counted in a rolling window; reaching a
    # threshold bans new bookings for that many days. Past the highest threshold, every further
    # step (the lowest threshold, 3) repeats the longest ban (assumption, pending review).
    ban_window_days: int = Field(default=30, ge=1)
    ban_days_by_marks: dict[int, int] = {3: 7, 6: 14, 9: 30}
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
                username="m1_app",
                password=self.app_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        if self.migration_database_url is None and self.owner_password:
            self.migration_database_url = URL.create(
                "postgresql+psycopg",
                username="m1_owner",
                password=self.owner_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        return self
