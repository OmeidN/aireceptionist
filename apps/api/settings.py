"""Runtime settings, read from environment variables (and a local .env in dev)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    api_port: int = 8000

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5433/aireceptionist",
        description="SQLAlchemy URL. Must use the psycopg (v3) driver.",
    )

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()
