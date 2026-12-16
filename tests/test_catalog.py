import pytest


def _admin(client):
    tokens = client.post(
        "/auth/login",
        json={"login": "admin", "password": "admin12345"},
    )
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _ivan(client):
    client.post(
        "/auth/register",
        json={
            "first_name": "Иван",
            "last_name": "Иванов",
            "login": "ivan",
            "password": "password1",
        },
    )
    tokens = client.post(
        "/auth/login",
        json={"login": "ivan", "password": "password1"},
    )
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _product(category_id, name="Крем", price="10.50", stock=3):
    return {
        "category_id": category_id,
        "name": name,
        "description": "Увлажняющий крем для лица",
        "price": price,
        "stock_quantity": stock,
    }


def test_category_created_by_admin(client):
    response = client.post("/categories", json={"name": "Сухая кожа"}, headers=_admin(client))

    assert response.status_code == 201
    assert response.json()["name"] == "Сухая кожа"


def test_category_duplicate_name(client):
    headers = _admin(client)
    assert client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).status_code == 201

    again = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers)

    assert again.status_code == 409


def test_user_cannot_create_category(client):
    response = client.post("/categories", json={"name": "Сухая кожа"}, headers=_ivan(client))

    assert response.status_code == 403


def test_create_category_without_token(client):
    response = client.post("/categories", json={"name": "Сухая кожа"})

    assert response.status_code == 401


def test_list_categories_is_public(client):
    client.post("/categories", json={"name": "Сухая кожа"}, headers=_admin(client))

    response = client.get("/categories")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["items"][0]["name"] == "Сухая кожа"


def test_category_not_found(client):
    response = client.get("/categories/999")

    assert response.status_code == 404


def test_product_created_by_admin(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    response = client.post("/products", json=_product(category["id"]), headers=headers)

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Крем"
    assert body["category_name"] == "Сухая кожа"
    assert body["stock_quantity"] == 3


def test_user_cannot_create_product(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()

    response = client.post(
        "/products",
        json=_product(category["id"]),
        headers=_ivan(client),
    )

    assert response.status_code == 403


def test_product_unknown_category(client):
    response = client.post("/products", json=_product(999), headers=_admin(client))

    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"name": ""},
        {"price": "0"},
        {"stock_quantity": -1},
    ],
)
def test_product_invalid(client, payload):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    body = _product(category["id"])
    body.update(payload)

    response = client.post("/products", json=body, headers=headers)

    assert response.status_code == 422


def test_products_filtered_by_category_and_price(client):
    headers = _admin(client)
    dry = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    makeup = client.post(
        "/categories",
        json={"name": "Декоративная косметика"},
        headers=headers,
    ).json()
    client.post("/products", json=_product(dry["id"], "Крем", "10.50"), headers=headers)
    client.post("/products", json=_product(dry["id"], "Сыворотка", "30.00"), headers=headers)
    client.post("/products", json=_product(makeup["id"], "Помада", "10.50"), headers=headers)

    response = client.get(
        "/products",
        params={"category_id": dry["id"], "price_min": "10", "price_max": "11"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Крем"


def test_product_is_public(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    created = client.post("/products", json=_product(category["id"]), headers=headers).json()

    response = client.get(f"/products/{created['id']}")

    assert response.status_code == 200
    assert response.json()["name"] == "Крем"


def test_product_not_found(client):
    response = client.get("/products/999")

    assert response.status_code == 404


def test_update_product_changes_only_sent_fields(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    created = client.post("/products", json=_product(category["id"]), headers=headers).json()

    response = client.patch(
        f"/products/{created['id']}",
        json={"price": "12.00"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["price"] == "12.00"
    assert body["name"] == "Крем"
    assert body["stock_quantity"] == 3


def test_update_product_unknown_category(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    created = client.post("/products", json=_product(category["id"]), headers=headers).json()

    response = client.patch(
        f"/products/{created['id']}",
        json={"category_id": 999},
        headers=headers,
    )

    assert response.status_code == 404
    assert client.get(f"/products/{created['id']}").json()["category_id"] == category["id"]


def test_delete_category_with_products(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    client.post("/products", json=_product(category["id"]), headers=headers)

    response = client.delete(f"/categories/{category['id']}", headers=headers)

    assert response.status_code == 409
    assert client.get(f"/categories/{category['id']}").status_code == 200


def test_delete_product_then_category(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    product = client.post("/products", json=_product(category["id"]), headers=headers).json()

    assert client.delete(f"/products/{product['id']}", headers=headers).status_code == 204
    assert client.delete(f"/categories/{category['id']}", headers=headers).status_code == 204
    assert client.get(f"/products/{product['id']}").status_code == 404
