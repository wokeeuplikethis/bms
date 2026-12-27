from functools import lru_cache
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

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
