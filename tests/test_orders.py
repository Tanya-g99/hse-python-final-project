import pytest


def _headers(client, login, password):
    tokens = client.post("/auth/login", json={"login": login, "password": password})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _register(client, first_name, last_name, login):
    client.post(
        "/auth/register",
        json={
            "first_name": first_name,
            "last_name": last_name,
            "login": login,
            "password": "password1",
        },
    )
    return _headers(client, login, "password1")


def _cream(client, stock=1, price="10.50"):
    admin = _headers(client, "admin", "admin12345")
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=admin).json()
    product = client.post(
        "/products",
        json={
            "category_id": category["id"],
            "name": "Крем",
            "description": "Увлажняющий крем для лица",
            "price": price,
            "stock_quantity": stock,
        },
        headers=admin,
    ).json()
    return admin, product["id"]


def test_order_from_cart(client):
    admin, product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan)

    response = client.post(
        "/orders",
        json={"phone": "+7(916)123-45-67", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["phone"] == "+79161234567"
    assert body["items"][0]["name"] == "Крем"
    assert body["items"][0]["quantity"] == 1
    assert body["items"][0]["unit_price"] == "10.50"
    assert client.get("/cart", headers=ivan).json()["total"] == 0
    assert client.get(f"/products/{product_id}").json()["stock_quantity"] == 0
    client.patch(f"/products/{product_id}", json={"price": "99.00"}, headers=admin)
    saved = client.get(f"/orders/{body['id']}", headers=ivan)
    assert saved.json()["items"][0]["unit_price"] == "10.50"


def test_not_enough_stock(client):
    _, product_id = _cream(client, stock=1)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": product_id, "quantity": 2}, headers=ivan)

    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 409
    assert client.get(f"/products/{product_id}").json()["stock_quantity"] == 1
    assert client.get("/cart", headers=ivan).json()["total"] == 1


def test_empty_cart(client):
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 409


def test_order_without_token(client):
    response = client.post("/orders", json={"phone": "89991234567", "address": "Москва"})

    assert response.status_code == 401


def test_admin_cannot_order(client):
    admin = _headers(client, "admin", "admin12345")

    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=admin,
    )

    assert response.status_code == 403


def test_other_user_cannot_read_order(client):
    _, product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    anna = _register(client, "Анна", "Андреева", "anna")
    client.post("/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan)
    order = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    ).json()

    assert client.get(f"/orders/{order['id']}", headers=anna).status_code == 404
    own = client.get("/orders", headers=ivan)
    assert own.status_code == 200
    assert own.json()["total"] == 1


def test_cannot_delete_product_in_order(client):
    admin, product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan)
    client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )

    response = client.delete(f"/products/{product_id}", headers=admin)

    assert response.status_code == 409


def test_phone_with_spaces(client):
    _, product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan)

    response = client.post(
        "/orders",
        json={"phone": "+7 916 123 45 67", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 422
