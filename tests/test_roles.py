def test_role_change_requires_token(client):
    response = client.patch("/users/1/role", json={"role": "user"})

    assert response.status_code == 401


def test_buyer_cannot_assign_role(client, headers, register):
    _, ivan = register("Иван", "Иванов", "ivan")
    admin = headers("admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]

    response = client.patch(
        f"/users/{admin_id}/role", json={"role": "user"}, headers=ivan
    )

    assert response.status_code == 403


def test_unknown_user_role(client, headers):
    admin = headers("admin", "admin12345")

    response = client.patch(
        "/users/999/role", json={"role": "admin"}, headers=admin
    )

    assert response.status_code == 404


def test_unknown_role_name(client, headers, register):
    admin = headers("admin", "admin12345")
    ivan_id, _ = register("Иван", "Иванов", "ivan")

    response = client.patch(
        f"/users/{ivan_id}/role", json={"role": "guest"}, headers=admin
    )

    assert response.status_code == 422


def test_admin_promotes_buyer(client, headers, register):
    admin = headers("admin", "admin12345")
    ivan_id, ivan = register("Иван", "Иванов", "ivan")

    response = client.patch(
        f"/users/{ivan_id}/role", json={"role": "admin"}, headers=admin
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["login"] == "ivan"
    assert "password" not in response.json()
    assert client.get("/auth/me", headers=ivan).json()["role"] == "admin"


def test_last_admin_cannot_be_demoted(client, headers, register):
    admin = headers("admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]
    ivan_id, ivan = register("Иван", "Иванов", "ivan")
    client.patch(
        f"/users/{ivan_id}/role", json={"role": "admin"}, headers=admin
    )

    demoted = client.patch(
        f"/users/{admin_id}/role", json={"role": "user"}, headers=admin
    )
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "user"

    last = client.patch(
        f"/users/{ivan_id}/role", json={"role": "user"}, headers=ivan
    )
    assert last.status_code == 409
    assert client.get("/auth/me", headers=ivan).json()["role"] == "admin"


def _cream(client, headers):
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=headers
    ).json()
    return client.post(
        "/products",
        json={
            "category_id": category["id"],
            "name": "Крем",
            "description": "Увлажняющий крем для лица",
            "price": "10.50",
            "stock_quantity": 3,
        },
        headers=headers,
    ).json()


def test_delete_user_requires_self_or_admin(client, headers, register):
    admin = headers("admin", "admin12345")
    ivan_id, ivan = register("Иван", "Иванов", "ivan")
    _, anna = register("Анна", "Андреева", "anna")

    assert client.delete(f"/users/{ivan_id}").status_code == 401
    assert client.delete(f"/users/{ivan_id}", headers=anna).status_code == 403
    assert client.delete(f"/users/{ivan_id}", headers=admin).status_code == 204


def test_buyer_deletes_self(client, headers, register):
    admin = headers("admin", "admin12345")
    product = _cream(client, admin)
    ivan_id, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart",
        json={"product_id": product["id"], "quantity": 1},
        headers=ivan,
    )
    client.get(f"/products/{product['id']}", headers=ivan)

    response = client.delete(f"/users/{ivan_id}", headers=ivan)

    assert response.status_code == 204
    assert client.get("/auth/me", headers=ivan).status_code == 401
    assert client.get(f"/products/{product['id']}").status_code == 200


def test_delete_with_orders_keeps_review(client, headers, register):
    admin = headers("admin", "admin12345")
    product = _cream(client, admin)
    ivan_id, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart",
        json={"product_id": product["id"], "quantity": 1},
        headers=ivan,
    )
    ordered = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert ordered.status_code == 201
    review = client.post(
        f"/products/{product['id']}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )
    assert review.status_code == 201

    response = client.delete(f"/users/{ivan_id}", headers=ivan)

    assert response.status_code == 204
    assert client.get("/auth/me", headers=ivan).status_code == 401
    rows = client.get(f"/products/{product['id']}/reviews").json()
    assert rows[0]["text"] == "Хороший крем"
    assert rows[0]["first_name"] == "Покупатель"
    assert rows[0]["last_name"] == "Удалён"


def test_last_admin_cannot_delete_self(client, headers):
    admin = headers("admin", "admin12345")
    admin_id = client.get("/auth/me", headers=admin).json()["id"]

    response = client.delete(f"/users/{admin_id}", headers=admin)

    assert response.status_code == 409
    assert client.get("/auth/me", headers=admin).json()["role"] == "admin"


def test_delete_unknown_user(client, headers):
    admin = headers("admin", "admin12345")

    assert client.delete("/users/999", headers=admin).status_code == 404
