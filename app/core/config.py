from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Gym AI Coach"
    environment: str = "local"
    database_url: str = "postgresql+psycopg://gym:gym@localhost:5432/gym"
    auto_create_tables: bool = True
    host: str = "127.0.0.1"
    port: int = 8000
    upload_dir: Path = Path("uploads")
    local_timezone: str = "Europe/Madrid"
    llm_provider: str = "mock"
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None
    vision_model: str | None = None
    request_timeout_seconds: float = Field(default=30.0, ge=1.0)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.local_timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

