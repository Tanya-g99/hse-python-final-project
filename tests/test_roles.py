def _headers(client, login, password):
    tokens = client.post("/auth/login", json={"login": login, "password": password})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _register(client, first_name, last_name, login):
    response = client.post(
        "/auth/register",
        json={
            "first_name": first_name,
            "last_name": last_name,
            "login": login,
            "password": "password1",
        },
    )
    return response.json()["id"], _headers(client, login, "password1")


def test_role_change_requires_token(client):
    response = client.patch("/users/1/role", json={"role": "user"})

    assert response.status_code == 401


def test_buyer_cannot_assign_role(client):
    _, ivan = _register(client, "Иван", "Иванов", "ivan")
    admin = _headers(client, "admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]

    response = client.patch(f"/users/{admin_id}/role", json={"role": "user"}, headers=ivan)

    assert response.status_code == 403


def test_unknown_user_role(client):
    admin = _headers(client, "admin", "admin12345")

    response = client.patch("/users/999/role", json={"role": "admin"}, headers=admin)

    assert response.status_code == 404


def test_unknown_role_name(client):
    admin = _headers(client, "admin", "admin12345")
    ivan_id, _ = _register(client, "Иван", "Иванов", "ivan")

    response = client.patch(f"/users/{ivan_id}/role", json={"role": "guest"}, headers=admin)

    assert response.status_code == 422


def test_admin_promotes_buyer(client):
    admin = _headers(client, "admin", "admin12345")
    ivan_id, ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.patch(f"/users/{ivan_id}/role", json={"role": "admin"}, headers=admin)

    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["login"] == "ivan"
    assert "password" not in response.json()
    assert client.get("/auth/me", headers=ivan).json()["role"] == "admin"


def test_last_admin_cannot_be_demoted(client):
    admin = _headers(client, "admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]
    ivan_id, ivan = _register(client, "Иван", "Иванов", "ivan")
    client.patch(f"/users/{ivan_id}/role", json={"role": "admin"}, headers=admin)

    demoted = client.patch(f"/users/{admin_id}/role", json={"role": "user"}, headers=admin)
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "user"

    last = client.patch(f"/users/{ivan_id}/role", json={"role": "user"}, headers=ivan)
    assert last.status_code == 409
    assert client.get("/auth/me", headers=ivan).json()["role"] == "admin"
