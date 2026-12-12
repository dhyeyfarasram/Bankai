"""Central configuration. All secrets come from environment variables,
never from source code (12-factor app principle)."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # No default on purpose: the app must refuse to start without a secret.
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    database_url: str = "sqlite:///./bankai.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
