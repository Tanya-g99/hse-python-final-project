import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app


@pytest.fixture
def database_path(tmp_path, monkeypatch):
    # Тесты пишут в отдельный файл, не в data/app.db
    path = tmp_path / "app.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{path}")
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()


@pytest.fixture
def client(database_path):
    with TestClient(app) as test_client:
        yield test_client
