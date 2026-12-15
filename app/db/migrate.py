"""Прогон миграций при старте"""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import ensure_data_dir, get_settings


def upgrade_database() -> None:
    settings = get_settings()
    ensure_data_dir(settings.sync_database_url())
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "head")
