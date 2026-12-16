import pytest


def _products(client, headers):
    admin = headers("admin", "admin12345")
    dry = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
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


def test_user_adds_to_cart(client, headers, register):
    _, cream_id, _ = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")

    response = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": 2},
        headers=ivan,
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Крем"
    assert response.json()["quantity"] == 2
    assert response.json()["line_sum"] == "21.00"


def test_second_add_increases_quantity(client, headers, register):
    _, cream_id, _ = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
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

    assert second.status_code == 200
    assert second.json()["id"] == first["id"]
    assert second.json()["quantity"] == 3


def test_cart_sum(client, headers, register):
    _, cream_id, lipstick_id = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": cream_id, "quantity": 2}, headers=ivan
    )
    client.post(
        "/cart", json={"product_id": lipstick_id, "quantity": 1}, headers=ivan
    )

    response = client.get("/cart", headers=ivan)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["sum"] == "41.00"


def test_cart_price_follows_catalog_and_promotion(client, headers, register):
    admin = headers("admin", "admin12345")
    _, cream_id, _ = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": cream_id, "quantity": 1}, headers=ivan
    )

    assert client.get("/cart", headers=ivan).json()["sum"] == "10.50"

    client.patch(
        f"/products/{cream_id}", json={"price": "20.00"}, headers=admin
    )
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

    assert (
        client.delete(
            f"/promotions/{created.json()['id']}", headers=admin
        ).status_code
        == 204
    )
    assert client.get("/cart", headers=ivan).json()["sum"] == "20.00"


def test_cart_without_token(client):
    response = client.get("/cart")

    assert response.status_code == 401


def test_admin_cannot_use_cart(client, headers):
    admin = headers("admin", "admin12345")

    response = client.get("/cart", headers=admin)

    assert response.status_code == 403


def test_unknown_product(client, register):
    _, ivan = register("Иван", "Иванов", "ivan")

    response = client.post(
        "/cart", json={"product_id": 999, "quantity": 1}, headers=ivan
    )

    assert response.status_code == 404


@pytest.mark.parametrize("quantity", [0, -1])
def test_quantity_must_be_positive(client, headers, register, quantity):
    _, cream_id, _ = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")

    response = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": quantity},
        headers=ivan,
    )

    assert response.status_code == 422


def test_cart_filter_by_category(client, headers, register):
    dry_id, cream_id, lipstick_id = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": cream_id, "quantity": 1}, headers=ivan
    )
    client.post(
        "/cart", json={"product_id": lipstick_id, "quantity": 1}, headers=ivan
    )

    response = client.get(
        "/cart", params={"category_id": dry_id}, headers=ivan
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Крем"
    assert body["sum"] == "10.50"


def test_cart_second_page_keeps_full_sum(client, headers, register):
    _, cream_id, lipstick_id = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": cream_id, "quantity": 1}, headers=ivan
    )
    client.post(
        "/cart", json={"product_id": lipstick_id, "quantity": 1}, headers=ivan
    )

    response = client.get("/cart", params={"page": 2, "size": 1}, headers=ivan)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 2
    assert body["size"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["name"] == "Помада"
    assert body["sum"] == "30.50"


def test_only_owner_updates_and_deletes(client, headers, register):
    _, cream_id, _ = _products(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    _, anna = register("Анна", "Андреева", "anna")
    item = client.post(
        "/cart",
        json={"product_id": cream_id, "quantity": 2},
        headers=ivan,
    ).json()

    assert (
        client.patch(
            f"/cart/{item['id']}",
            json={"quantity": 1},
            headers=anna,
        ).status_code
        == 404
    )

    updated = client.patch(
        f"/cart/{item['id']}",
        json={"quantity": 1},
        headers=ivan,
    )
    assert updated.status_code == 200
    assert updated.json()["quantity"] == 1
    assert updated.json()["name"] == "Крем"

    assert (
        client.delete(f"/cart/{item['id']}", headers=anna).status_code == 404
    )
    assert (
        client.delete(f"/cart/{item['id']}", headers=ivan).status_code == 204
    )
    assert client.get("/cart", headers=ivan).json()["total"] == 0
