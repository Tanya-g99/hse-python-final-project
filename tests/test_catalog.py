import pytest


def _product(category_id, name="Крем", price="10.50", stock=3):
    return {
        "category_id": category_id,
        "name": name,
        "description": "Увлажняющий крем для лица",
        "price": price,
        "stock_quantity": stock,
    }


def test_category_created_by_admin(client, headers):
    response = client.post(
        "/categories",
        json={"name": "Сухая кожа"},
        headers=headers("admin", "admin12345"),
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Сухая кожа"


def test_category_duplicate_name(client, headers):
    admin = headers("admin", "admin12345")
    assert (
        client.post(
            "/categories", json={"name": "Сухая кожа"}, headers=admin
        ).status_code
        == 201
    )

    again = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    )

    assert again.status_code == 409


def test_user_cannot_create_category(client, register):
    response = client.post(
        "/categories",
        json={"name": "Сухая кожа"},
        headers=register("Иван", "Иванов", "ivan")[1],
    )

    assert response.status_code == 403


def test_create_category_without_token(client):
    response = client.post("/categories", json={"name": "Сухая кожа"})

    assert response.status_code == 401


def test_list_categories_is_public(client, headers):
    client.post(
        "/categories",
        json={"name": "Сухая кожа"},
        headers=headers("admin", "admin12345"),
    )

    response = client.get("/categories")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["items"][0]["name"] == "Сухая кожа"


def test_admin_renames_category(client, headers):
    admin = headers("admin", "admin12345")
    created = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()

    response = client.patch(
        f"/categories/{created['id']}",
        json={"name": "Жирная кожа"},
        headers=admin,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Жирная кожа"
    assert (
        client.get(f"/categories/{created['id']}").json()["name"]
        == "Жирная кожа"
    )


def test_categories_second_page(client, headers):
    admin = headers("admin", "admin12345")
    client.post("/categories", json={"name": "Сухая кожа"}, headers=admin)
    second = client.post(
        "/categories", json={"name": "Жирная кожа"}, headers=admin
    ).json()

    response = client.get("/categories", params={"page": 2, "size": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 2
    assert body["size"] == 1
    assert [item["id"] for item in body["items"]] == [second["id"]]


def test_products_second_page(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    client.post(
        "/products", json=_product(category["id"], "Крем"), headers=admin
    )
    serum = client.post(
        "/products",
        json=_product(category["id"], "Сыворотка", "30.00"),
        headers=admin,
    ).json()

    response = client.get("/products", params={"page": 2, "size": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 2
    assert body["size"] == 1
    assert [item["id"] for item in body["items"]] == [serum["id"]]


def test_category_not_found(client):
    response = client.get("/categories/999")

    assert response.status_code == 404


def test_product_created_by_admin(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    response = client.post(
        "/products", json=_product(category["id"]), headers=admin
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Крем"
    assert body["category_name"] == "Сухая кожа"
    assert body["stock_quantity"] == 3


def test_user_cannot_create_product(client, headers, register):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()

    response = client.post(
        "/products",
        json=_product(category["id"]),
        headers=register("Иван", "Иванов", "ivan")[1],
    )

    assert response.status_code == 403


def test_product_unknown_category(client, headers):
    response = client.post(
        "/products", json=_product(999), headers=headers("admin", "admin12345")
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"name": ""},
        {"price": "0"},
        {"stock_quantity": -1},
    ],
)
def test_product_invalid(client, headers, payload):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    body = _product(category["id"])
    body.update(payload)

    response = client.post("/products", json=body, headers=admin)

    assert response.status_code == 422


def test_products_filtered_by_category_and_price(client, headers):
    admin = headers("admin", "admin12345")
    dry = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    makeup = client.post(
        "/categories",
        json={"name": "Декоративная косметика"},
        headers=admin,
    ).json()
    client.post(
        "/products", json=_product(dry["id"], "Крем", "10.50"), headers=admin
    )
    client.post(
        "/products",
        json=_product(dry["id"], "Сыворотка", "30.00"),
        headers=admin,
    )
    client.post(
        "/products",
        json=_product(makeup["id"], "Помада", "10.50"),
        headers=admin,
    )

    response = client.get(
        "/products",
        params={
            "category_id": dry["id"],
            "price_min": "10",
            "price_max": "11",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Крем"


def test_product_is_public(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    created = client.post(
        "/products", json=_product(category["id"]), headers=admin
    ).json()

    response = client.get(f"/products/{created['id']}")

    assert response.status_code == 200
    assert response.json()["name"] == "Крем"


def test_product_not_found(client):
    response = client.get("/products/999")

    assert response.status_code == 404


def test_update_product_changes_only_sent_fields(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    created = client.post(
        "/products", json=_product(category["id"]), headers=admin
    ).json()

    response = client.patch(
        f"/products/{created['id']}",
        json={"price": "12.00"},
        headers=admin,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["price"] == "12.00"
    assert body["name"] == "Крем"
    assert body["stock_quantity"] == 3


def test_update_product_unknown_category(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    created = client.post(
        "/products", json=_product(category["id"]), headers=admin
    ).json()

    response = client.patch(
        f"/products/{created['id']}",
        json={"category_id": 999},
        headers=admin,
    )

    assert response.status_code == 404
    assert (
        client.get(f"/products/{created['id']}").json()["category_id"]
        == category["id"]
    )


def test_delete_category_with_products(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    client.post("/products", json=_product(category["id"]), headers=admin)

    response = client.delete(f"/categories/{category['id']}", headers=admin)

    assert response.status_code == 409
    assert client.get(f"/categories/{category['id']}").status_code == 200


def test_delete_product_then_category(client, headers):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    product = client.post(
        "/products", json=_product(category["id"]), headers=admin
    ).json()

    assert (
        client.delete(f"/products/{product['id']}", headers=admin).status_code
        == 204
    )
    assert (
        client.delete(
            f"/categories/{category['id']}", headers=admin
        ).status_code
        == 204
    )
    assert client.get(f"/products/{product['id']}").status_code == 404


def _catalog(client, headers, register):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    cream = client.post(
        "/products",
        json=_product(category["id"], "Крем", "10.00"),
        headers=admin,
    ).json()
    serum = client.post(
        "/products",
        json=_product(category["id"], "Сыворотка", "30.00"),
        headers=admin,
    ).json()
    lipstick = client.post(
        "/products",
        json=_product(category["id"], "Помада", "20.00"),
        headers=admin,
    ).json()
    client.post(
        "/promotions",
        json={
            "name": "На сыворотку",
            "description": "Половина цены",
            "discount_percent": 50,
            "duration_seconds": 3600,
            "product_ids": [serum["id"]],
        },
        headers=admin,
    )
    ivan = register("Иван", "Иванов", "ivan")[1]
    for product_id in (cream["id"], lipstick["id"]):
        client.post(
            "/cart",
            json={"product_id": product_id, "quantity": 1},
            headers=ivan,
        )
        ordered = client.post(
            "/orders",
            json={"phone": "89991234567", "address": "Москва"},
            headers=ivan,
        )
        assert ordered.status_code == 201
    client.post(
        f"/products/{cream['id']}/reviews", json={"rating": 5}, headers=ivan
    )
    client.post(
        f"/products/{lipstick['id']}/reviews", json={"rating": 1}, headers=ivan
    )
    return admin


def _names(client, **params):
    response = client.get("/products", params=params)
    assert response.status_code == 200
    return [item["name"] for item in response.json()["items"]]


def test_products_sorted_by_id_without_sort(client, headers, register):
    _catalog(client, headers, register)

    assert _names(client) == ["Крем", "Сыворотка", "Помада"]


def test_products_sorted_by_sale_price(client, headers, register):
    _catalog(client, headers, register)

    assert _names(client, sort="price") == ["Крем", "Сыворотка", "Помада"]
    assert _names(client, sort="price", direction="desc") == [
        "Помада",
        "Сыворотка",
        "Крем",
    ]


def test_products_sorted_by_discount(client, headers, register):
    _catalog(client, headers, register)

    assert _names(client, sort="discount", direction="desc") == [
        "Сыворотка",
        "Крем",
        "Помада",
    ]


def test_products_sorted_by_rating_puts_empty_last(client, headers, register):
    _catalog(client, headers, register)

    assert _names(client, sort="rating", direction="desc") == [
        "Крем",
        "Помада",
        "Сыворотка",
    ]
    assert _names(client, sort="rating", direction="asc") == [
        "Помада",
        "Крем",
        "Сыворотка",
    ]


def test_zero_stock_goes_last_and_removed_is_hidden(client, headers, register):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    cream = client.post(
        "/products",
        json=_product(category["id"], "Крем", "5.00", stock=0),
        headers=admin,
    ).json()
    client.post(
        "/products",
        json=_product(category["id"], "Сыворотка", "30.00", stock=2),
        headers=admin,
    )
    lipstick = client.post(
        "/products",
        json=_product(category["id"], "Помада", "1.00", stock=1),
        headers=admin,
    ).json()
    ivan = register("Иван", "Иванов", "ivan")[1]
    client.post(
        "/cart",
        json={"product_id": lipstick["id"], "quantity": 1},
        headers=ivan,
    )
    ordered = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert ordered.status_code == 201
    assert (
        client.delete(f"/products/{lipstick['id']}", headers=admin).status_code
        == 204
    )

    assert _names(client, sort="price") == ["Сыворотка", "Крем"]
    assert _names(client) == ["Сыворотка", "Крем"]
    assert client.get(f"/products/{cream['id']}").json()["stock_quantity"] == 0
    assert (
        client.get(f"/products/{lipstick['id']}", headers=admin).status_code
        == 404
    )
    saved = client.get("/orders", headers=ivan).json()["items"][0]["items"][0]
    assert saved["name"] == "Помада"
    assert saved["product_id"] is None


def test_unknown_sort_rejected(client):
    response = client.get("/products", params={"sort": "name"})

    assert response.status_code == 422
