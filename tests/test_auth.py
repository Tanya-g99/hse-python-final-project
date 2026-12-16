import pytest

IVAN = {
    "first_name": "Иван",
    "last_name": "Иванов",
    "login": "ivan",
    "password": "password1",
}


def test_register(client):
    response = client.post("/auth/register", json=IVAN)

    assert response.status_code == 201
    body = response.json()
    assert body["login"] == "ivan"
    assert body["first_name"] == "Иван"
    assert body["last_name"] == "Иванов"
    assert body["role"] == "user"
    assert body["email"] is None
    assert "password" not in body
    assert "password_hash" not in body


def test_register_with_email(client):
    response = client.post(
        "/auth/register",
        json={**IVAN, "email": "ivan@example.com"},
    )

    assert response.status_code == 201
    assert response.json()["email"] == "ivan@example.com"


def test_register_duplicate_email(client):
    first = {**IVAN, "email": "ivan@example.com"}
    second = {
        "first_name": "Анна",
        "last_name": "Андреева",
        "login": "anna",
        "password": "password1",
        "email": "ivan@example.com",
    }
    assert client.post("/auth/register", json=first).status_code == 201

    response = client.post("/auth/register", json=second)

    assert response.status_code == 409


def test_register_invalid_email(client):
    response = client.post(
        "/auth/register",
        json={**IVAN, "email": "не почта"},
    )

    assert response.status_code == 422


def test_register_duplicate_login(client):
    assert client.post("/auth/register", json=IVAN).status_code == 201

    again = client.post("/auth/register", json=IVAN)

    assert again.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {
            "first_name": "иван",
            "last_name": "Иванов",
            "login": "ivan",
            "password": "password1",
        },
        {
            "first_name": "Иван",
            "last_name": "Иванов",
            "login": "iv",
            "password": "password1",
        },
        {
            "first_name": "Иван",
            "last_name": "Иванов",
            "login": "ivan",
            "password": "short",
        },
    ],
)
def test_register_invalid(client, payload):
    response = client.post("/auth/register", json=payload)

    assert response.status_code == 422


def test_login_same_error_for_unknown_user_and_bad_password(client):
    client.post("/auth/register", json=IVAN)
    wrong_password = client.post(
        "/auth/login",
        json={"login": "ivan", "password": "wrongpass"},
    )
    unknown_login = client.post(
        "/auth/login",
        json={"login": "nobody", "password": "wrongpass"},
    )

    assert wrong_password.status_code == 401
    assert unknown_login.status_code == 401
    assert wrong_password.json() == unknown_login.json()


def test_login_and_me(client):
    client.post("/auth/register", json=IVAN)
    tokens = client.post(
        "/auth/login",
        json={"login": "ivan", "password": "password1"},
    )

    assert tokens.status_code == 200
    body = tokens.json()
    assert body["token_type"] == "bearer"
    me = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["login"] == "ivan"
    assert client.get("/auth/me").status_code == 401


def test_refresh_replaces_old_token(client):
    client.post("/auth/register", json=IVAN)
    tokens = client.post(
        "/auth/login",
        json={"login": "ivan", "password": "password1"},
    )
    refresh_token = tokens.json()["refresh_token"]
    refreshed = client.post(
        "/auth/refresh", json={"refresh_token": refresh_token}
    )

    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != refresh_token
    reused = client.post(
        "/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert reused.status_code == 401


def test_change_password_clears_refresh(client):
    client.post("/auth/register", json=IVAN)
    tokens = client.post(
        "/auth/login",
        json={"login": "ivan", "password": "password1"},
    ).json()
    changed = client.post(
        "/auth/password",
        json={"old_password": "password1", "new_password": "password2"},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert changed.status_code == 200
    stale = client.post(
        "/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert stale.status_code == 401
    login = client.post(
        "/auth/login",
        json={"login": "ivan", "password": "password2"},
    )
    assert login.status_code == 200


def test_admin_created_on_startup(client):
    tokens = client.post(
        "/auth/login",
        json={"login": "admin", "password": "admin12345"},
    )

    assert tokens.status_code == 200
    me = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {tokens.json()['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    assert me.json()["login"] == "admin"
