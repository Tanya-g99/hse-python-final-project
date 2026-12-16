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


def _catalog(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    cream = client.post("/products", json=_product(category["id"], "Крем", "10.00"), headers=headers).json()
    serum = client.post("/products", json=_product(category["id"], "Сыворотка", "30.00"), headers=headers).json()
    lipstick = client.post("/products", json=_product(category["id"], "Помада", "20.00"), headers=headers).json()
    client.post(
        "/promotions",
        json={
            "name": "На сыворотку",
            "description": "Половина цены",
            "discount_percent": 50,
            "duration_seconds": 3600,
            "product_ids": [serum["id"]],
        },
        headers=headers,
    )
    ivan = _ivan(client)
    for product_id in (cream["id"], lipstick["id"]):
        client.post("/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan)
        ordered = client.post(
            "/orders",
            json={"phone": "89991234567", "address": "Москва"},
            headers=ivan,
        )
        assert ordered.status_code == 201
    client.post(f"/products/{cream['id']}/reviews", json={"rating": 5}, headers=ivan)
    client.post(f"/products/{lipstick['id']}/reviews", json={"rating": 1}, headers=ivan)
    return headers


def _names(client, **params):
    response = client.get("/products", params=params)
    assert response.status_code == 200
    return [item["name"] for item in response.json()["items"]]


def test_products_sorted_by_id_without_sort(client):
    _catalog(client)

    assert _names(client) == ["Крем", "Сыворотка", "Помада"]


def test_products_sorted_by_sale_price(client):
    _catalog(client)

    assert _names(client, sort="price") == ["Крем", "Сыворотка", "Помада"]
    assert _names(client, sort="price", direction="desc") == ["Помада", "Сыворотка", "Крем"]


def test_products_sorted_by_discount(client):
    _catalog(client)

    assert _names(client, sort="discount", direction="desc") == ["Сыворотка", "Крем", "Помада"]


def test_products_sorted_by_rating_puts_empty_last(client):
    _catalog(client)

    assert _names(client, sort="rating", direction="desc") == ["Крем", "Помада", "Сыворотка"]
    assert _names(client, sort="rating", direction="asc") == ["Помада", "Крем", "Сыворотка"]


def test_zero_stock_goes_last_and_removed_is_hidden(client):
    headers = _admin(client)
    category = client.post("/categories", json={"name": "Сухая кожа"}, headers=headers).json()
    cream = client.post(
        "/products",
        json=_product(category["id"], "Крем", "5.00", stock=0),
        headers=headers,
    ).json()
    client.post(
        "/products",
        json=_product(category["id"], "Сыворотка", "30.00", stock=2),
        headers=headers,
    )
    lipstick = client.post(
        "/products",
        json=_product(category["id"], "Помада", "1.00", stock=1),
        headers=headers,
    ).json()
    ivan = _ivan(client)
    client.post("/cart", json={"product_id": lipstick["id"], "quantity": 1}, headers=ivan)
    ordered = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert ordered.status_code == 201
    assert client.delete(f"/products/{lipstick['id']}", headers=headers).status_code == 204

    assert _names(client, sort="price") == ["Сыворотка", "Крем"]
    assert _names(client) == ["Сыворотка", "Крем"]
    admin_names = [item["name"] for item in client.get("/products", headers=headers).json()["items"]]
    assert admin_names == ["Сыворотка", "Крем", "Помада"]
    assert client.get(f"/products/{cream['id']}").json()["stock_quantity"] == 0
    assert client.get(f"/products/{lipstick['id']}").status_code == 404
    assert client.get(f"/products/{lipstick['id']}", headers=headers).json()["stock_quantity"] is None


def test_unknown_sort_rejected(client):
    response = client.get("/products", params={"sort": "name"})

    assert response.status_code == 422
