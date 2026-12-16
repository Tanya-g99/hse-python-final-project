def test_purchase_and_review(client, headers, register):
    """Покупка и отзыв"""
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
            "stock_quantity": 5,
        },
        headers=admin,
    ).json()
    client.post(
        "/products",
        json={
            "category_id": dry["id"],
            "name": "Сыворотка",
            "description": "Сыворотка для лица",
            "price": "30.00",
            "stock_quantity": 5,
        },
        headers=admin,
    )
    lipstick = client.post(
        "/products",
        json={
            "category_id": makeup["id"],
            "name": "Помада",
            "description": "Красная помада",
            "price": "20.00",
            "stock_quantity": 5,
        },
        headers=admin,
    ).json()
    by_price = client.get("/products", params={"sort": "price"}).json()
    assert [item["name"] for item in by_price["items"]] == [
        "Крем",
        "Помада",
        "Сыворотка",
    ]

    _, ivan = register("Иван", "Иванов", "ivan")
    _, anna = register("Анна", "Андреева", "anna")
    tokens = client.post(
        "/auth/login", json={"login": "ivan", "password": "password1"}
    ).json()
    assert "access_token" in tokens

    assert (
        client.get(f"/products/{cream['id']}", headers=ivan).status_code == 200
    )
    client.get(f"/products/{cream['id']}", headers=ivan)
    views = client.get("/views", headers=ivan).json()
    assert len(views) == 1
    assert views[0]["name"] == "Крем"

    assert client.get(
        f"/products/{cream['id']}/reviews/allowed", headers=ivan
    ).json() == {"allowed": False}
    refused_review = client.post(
        f"/products/{cream['id']}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )
    assert refused_review.status_code == 409

    added = client.post(
        "/cart",
        json={"product_id": cream["id"], "quantity": 1},
        headers=ivan,
    ).json()
    changed = client.patch(
        f"/cart/{added['id']}", json={"quantity": 2}, headers=ivan
    )
    assert changed.status_code == 200
    assert client.get("/cart", headers=ivan).json()["sum"] == "21.00"

    order = client.post(
        "/orders",
        json={"phone": "+7(916)123-45-67", "address": "Москва"},
        headers=ivan,
    )
    assert order.status_code == 201
    body = order.json()
    assert body["phone"] == "+79161234567"
    assert body["items"][0]["quantity"] == 2
    assert body["items"][0]["unit_price"] == "10.50"
    assert client.get("/cart", headers=ivan).json()["total"] == 0
    assert client.get(f"/orders/{body['id']}", headers=anna).status_code == 404

    client.patch(
        f"/products/{cream['id']}", json={"price": "99.00"}, headers=admin
    )
    saved = client.get(f"/orders/{body['id']}", headers=ivan).json()
    assert saved["items"][0]["unit_price"] == "10.50"

    assert client.get(
        f"/products/{cream['id']}/reviews/allowed", headers=ivan
    ).json() == {"allowed": True}
    review = client.post(
        f"/products/{cream['id']}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )
    assert review.status_code == 201
    again = client.post(
        f"/products/{cream['id']}/reviews",
        json={"text": "Ещё раз", "rating": 4},
        headers=ivan,
    )
    assert again.status_code == 409
    rated = client.get("/products", params={"rating_min": 5}).json()
    assert [item["name"] for item in rated["items"]] == ["Крем"]

    promotion = client.post(
        "/promotions",
        json={
            "name": "На сухую кожу",
            "description": "Скидка на категорию",
            "discount_percent": 20,
            "duration_seconds": 3600,
            "category_id": dry["id"],
        },
        headers=admin,
    )
    assert promotion.status_code == 201
    cream_line = client.post(
        "/cart",
        json={"product_id": cream["id"], "quantity": 1},
        headers=ivan,
    ).json()
    lipstick_line = client.post(
        "/cart",
        json={"product_id": lipstick["id"], "quantity": 1},
        headers=ivan,
    ).json()
    assert cream_line["price"] == "79.20"
    assert lipstick_line["price"] == "20.00"
    assert client.get("/cart", headers=ivan).json()["sum"] == "99.20"

    second = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert second.status_code == 201
    prices = {
        item["name"]: item["unit_price"] for item in second.json()["items"]
    }
    assert prices == {"Крем": "79.20", "Помада": "20.00"}
    assert (
        client.delete(
            f"/promotions/{promotion.json()['id']}", headers=admin
        ).status_code
        == 204
    )
    kept = client.get(f"/orders/{second.json()['id']}", headers=ivan).json()
    assert {
        item["name"]: item["unit_price"] for item in kept["items"]
    } == prices
