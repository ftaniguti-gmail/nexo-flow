"""Application configuration loaded from environment variables."""

from functools import cache
from typing import Final

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_APP_NAME: Final[str] = "NexoFlow"
DEFAULT_ENV: Final[str] = "development"
DEFAULT_DATABASE_URL: Final[str] = (
    "postgresql+asyncpg://nexoflow:nexoflow@localhost:5432/nexoflow"
)
DEFAULT_JWT_SECRET_KEY: Final[str] = "nexoflow-dev-jwt-secret-change-me"


class Settings(BaseSettings):
    """Runtime settings for the NexoFlow application."""

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    APP_NAME: str = DEFAULT_APP_NAME
    ENV: str = DEFAULT_ENV
    DATABASE_URL: str = DEFAULT_DATABASE_URL
    JWT_SECRET_KEY: str = DEFAULT_JWT_SECRET_KEY


@cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()
