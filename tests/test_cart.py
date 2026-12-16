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


def _products(client):
    admin = _headers(client, "admin", "admin12345")
    dry = client.post("/categories", json={"name": "Сухая кожа"}, headers=admin).json()
    makeup = client.post(
        "/categories",
        json={"name": "Декоративная косметика"},
        headers=admin,
    ).json()
    cream = client.post(
        "/products",
        json={
            "category_id": dry["id"],
            "name": "Крем",
            "description": "Увлажняющий крем для лица",
            "price": "10.50",
            "stock_quantity": 3,
        },
        headers=admin,
    ).json()
    lipstick = client.post(
        "/products",
        json={
            "category_id": makeup["id"],
            "name": "Помада",
            "description": "Красная помада",
            "price": "20.00",
            "stock_quantity": 2,
        },
        headers=admin,
    ).json()
    return dry["id"], cream["id"], lipstick["id"]


def test_user_adds_to_cart(client):
    _, cream_id, _ = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": 2},
        headers=ivan,
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Крем"
    assert response.json()["quantity"] == 2
    assert response.json()["line_sum"] == "21.00"


def test_second_add_increases_quantity(client):
    _, cream_id, _ = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    first = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": 2},
        headers=ivan,
    ).json()
    second = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": 1},
        headers=ivan,
    )

    assert second.status_code == 201
    assert second.json()["id"] == first["id"]
    assert second.json()["quantity"] == 3


def test_cart_sum(client):
    _, cream_id, lipstick_id = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": cream_id, "quantity": 2}, headers=ivan)
    client.post("/cart", json={"product_id": lipstick_id, "quantity": 1}, headers=ivan)

    response = client.get("/cart", headers=ivan)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["sum"] == "41.00"


def test_cart_price_follows_catalog_and_promotion(client):
    admin = _headers(client, "admin", "admin12345")
    _, cream_id, _ = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": cream_id, "quantity": 1}, headers=ivan)

    assert client.get("/cart", headers=ivan).json()["sum"] == "10.50"

    client.patch(f"/products/{cream_id}", json={"price": "20.00"}, headers=admin)
    assert client.get("/cart", headers=ivan).json()["sum"] == "20.00"

    created = client.post(
        "/promotions",
        json={
            "name": "На крем",
            "description": "Половина цены",
            "discount_percent": 50,
            "duration_seconds": 3600,
            "product_ids": [cream_id],
        },
        headers=admin,
    )
    assert created.status_code == 201
    assert client.get("/cart", headers=ivan).json()["sum"] == "10.00"

    assert client.delete(f"/promotions/{created.json()['id']}", headers=admin).status_code == 204
    assert client.get("/cart", headers=ivan).json()["sum"] == "20.00"


def test_cart_without_token(client):
    response = client.get("/cart")

    assert response.status_code == 401


def test_admin_cannot_use_cart(client):
    admin = _headers(client, "admin", "admin12345")

    response = client.get("/cart", headers=admin)

    assert response.status_code == 403


def test_unknown_product(client):
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post("/cart", json={"product_id": 999, "quantity": 1}, headers=ivan)

    assert response.status_code == 404


@pytest.mark.parametrize("quantity", [0, -1])
def test_quantity_must_be_positive(client, quantity):
    _, cream_id, _ = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": quantity},
        headers=ivan,
    )

    assert response.status_code == 422


def test_cart_filter_by_category(client):
    dry_id, cream_id, lipstick_id = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    client.post("/cart", json={"product_id": cream_id, "quantity": 1}, headers=ivan)
    client.post("/cart", json={"product_id": lipstick_id, "quantity": 1}, headers=ivan)

    response = client.get("/cart", params={"category_id": dry_id}, headers=ivan)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Крем"
    assert body["sum"] == "10.50"


def test_only_owner_updates_and_deletes(client):
    _, cream_id, _ = _products(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    anna = _register(client, "Анна", "Андреева", "anna")
    item = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": 2},
        headers=ivan,
    ).json()

    assert client.patch(
        f"/cart/{item['id']}",
        json={"quantity": 1},
        headers=anna,
    ).status_code == 404

    updated = client.patch(
        f"/cart/{item['id']}",
        json={"quantity": 1},
        headers=ivan,
    )
    assert updated.status_code == 200
    assert updated.json()["quantity"] == 1
    assert updated.json()["name"] == "Крем"

    assert client.delete(f"/cart/{item['id']}", headers=anna).status_code == 404
    assert client.delete(f"/cart/{item['id']}", headers=ivan).status_code == 204
    assert client.get("/cart", headers=ivan).json()["total"] == 0
