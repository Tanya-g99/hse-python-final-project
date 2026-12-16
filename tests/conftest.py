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


@pytest.fixture
def headers(client):
    def _headers(login, password):
        tokens = client.post(
            "/auth/login", json={"login": login, "password": password}
        )
        return {"Authorization": f"Bearer {tokens.json()['access_token']}"}

    return _headers


@pytest.fixture
def register(client, headers):
    def _register(first_name, last_name, login):
        response = client.post(
            "/auth/register",
            json={
                "first_name": first_name,
                "last_name": last_name,
                "login": login,
                "password": "password1",
            },
        )
        assert response.status_code == 201
        assert response.json()["role"] == "user"
        return response.json()["id"], headers(login, "password1")

    return _register
