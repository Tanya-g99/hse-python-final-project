def test_role_change_requires_token(client):
    response = client.patch("/users/1/role", json={"role": "user"})

    assert response.status_code == 401

def test_buyer_cannot_assign_role(client, headers, register):
    _, ivan = register("Иван", "Иванов", "ivan")
    admin = headers("admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]

    response = client.patch(f"/users/{admin_id}/role", json={"role": "user"}, headers=ivan)

    assert response.status_code == 403

def test_unknown_user_role(client, headers):
    admin = headers("admin", "admin12345")

    response = client.patch("/users/999/role", json={"role": "admin"}, headers=admin)

    assert response.status_code == 404

def test_unknown_role_name(client, headers, register):
    admin = headers("admin", "admin12345")
    ivan_id, _ = register("Иван", "Иванов", "ivan")

    response = client.patch(f"/users/{ivan_id}/role", json={"role": "guest"}, headers=admin)

    assert response.status_code == 422

def test_admin_promotes_buyer(client, headers, register):
    admin = headers("admin", "admin12345")
    ivan_id, ivan = register("Иван", "Иванов", "ivan")

    response = client.patch(f"/users/{ivan_id}/role", json={"role": "admin"}, headers=admin)

    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["login"] == "ivan"
    assert "password" not in response.json()
    assert client.get("/auth/me", headers=ivan).json()["role"] == "admin"

def test_last_admin_cannot_be_demoted(client, headers, register):
    admin = headers("admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]
    ivan_id, ivan = register("Иван", "Иванов", "ivan")
    client.patch(f"/users/{ivan_id}/role", json={"role": "admin"}, headers=admin)

    demoted = client.patch(f"/users/{admin_id}/role", json={"role": "user"}, headers=admin)
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "user"

    last = client.patch(f"/users/{ivan_id}/role", json={"role": "user"}, headers=ivan)
    assert last.status_code == 409
    assert client.get("/auth/me", headers=ivan).json()["role"] == "admin"
