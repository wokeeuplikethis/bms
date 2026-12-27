from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BMS_", extra="ignore")

    app_name: str = "BMS"
    environment: str = "development"
    secret_key: str = "replace-this-with-a-long-random-secret"
    database_url: str = "postgresql+psycopg://bms:change-me@localhost:5432/bms"
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    session_ttl_hours: int = 12
    setup_token: str = ""
    # Comma-separated IPs/CIDRs allowed to supply X-Forwarded-For.
    trusted_proxy_ips: str = ""

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_driver(cls, value: str) -> str:
        # Neon provides postgresql:// URLs; this project uses psycopg 3.
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value.removeprefix("postgres://")
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
