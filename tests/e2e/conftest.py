"""Вход и регистрация для сквозных сценариев"""

import pytest


@pytest.fixture
def headers(client):
    def _headers(login, password):
        tokens = client.post("/auth/login", json={"login": login, "password": password})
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
