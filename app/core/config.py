"""Настройки из окружения"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret_key: str = "dev-only-change-me-to-a-long-secret"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "shop"
    jwt_audience: str = "shop-api"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    admin_login: str = "admin"
    admin_password: str = "admin12345"
    admin_first_name: str = "Админ"
    admin_last_name: str = "Магазин"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def sync_database_url(self) -> str:
        # Сайт открывает файл через aiosqlite. Миграции идут синхронно, им
        # оставляем sqlite://
        return self.database_url.replace("sqlite+aiosqlite://", "sqlite://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def ensure_data_dir(sync_url: str) -> None:
    prefix = "sqlite:///"
    if not sync_url.startswith(prefix):
        return
    raw = sync_url.removeprefix(prefix)
    if raw in {"", ":memory:"}:
        return
    path = Path(raw)
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)
